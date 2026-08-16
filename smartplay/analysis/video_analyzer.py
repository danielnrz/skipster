import csv
from pathlib import Path

import av
import cv2

from smartplay.analysis.actor_tracker import ActorTracker
from smartplay.analysis.scene_cut_detector import SceneCutDetector

# Scene-cut detection runs on every decoded frame (not just sampled ones),
# so its per-frame cost dominates analysis time on longer videos. Content
# detection is essentially resolution-independent (it averages per-pixel
# difference), so feeding it a downscaled frame is standard practice
# (PySceneDetect's own CLI does the same via --downscale) and cuts the
# dominant cost with no meaningful accuracy loss.
#
# Downscaling via cv2.resize on a plain to_ndarray() capture is ~2.7x
# faster than av.VideoFrame.reformat(width=..., height=...) for this --
# reformat's per-call swscale setup overhead dominates at small frame
# sizes, measured directly rather than assumed.
SCENE_CUT_MAX_WIDTH = 480

# Checking every 4th decoded frame for a scene cut (instead of every one)
# cuts both the decode->ndarray conversion and PySceneDetect's own
# per-frame cost, which profiling showed as a large aggregate chunk.
# Tested against strides 2/4/6/8/12 on real footage: 4 already matches
# stride=2 exactly (identical detected actor segments/timing) while being
# meaningfully faster; higher strides gave only marginal further gains
# with less certainty on very fast-cut content, so 4 is the safe pick.
# Sample frames are always processed regardless of this stride, so
# recognition timing is unaffected.
SCENE_CUT_FRAME_STRIDE = 4


class AnalysisCancelledError(Exception):
    pass


class VideoAnalyzer:
    def __init__(
        self,
        reference_actors,
        sample_interval=0.25,
        identity_threshold=0.30,
        scene_threshold=30.0,
        minimum_scene_length=0.40,
    ):
        self.reference_actors = self.normalize_reference_actors(reference_actors)

        self.sample_interval = float(sample_interval)

        if self.sample_interval <= 0:
            raise ValueError("Sample interval must be greater than zero.")

        self.analysis_fps = 1.0 / self.sample_interval

        self.identity_threshold = float(identity_threshold)
        self.scene_threshold = float(scene_threshold)
        self.minimum_scene_length = float(minimum_scene_length)

    def normalize_reference_actors(self, reference_actors):
        actors = []

        for actor in reference_actors:
            paths = [str(path).strip() for path in actor["reference_paths"] if str(path).strip()]

            if paths:
                actors.append({"key": str(actor["key"]), "reference_paths": paths})

        if not actors:
            raise ValueError("At least one reference actor is required.")

        return actors

    def emit(self, callback, message=""):
        if callback is not None:
            callback(message)

    def get_video_end_second(self, container, video_stream):
        if video_stream.duration is not None:
            return float(video_stream.duration * video_stream.time_base)

        if container.duration is not None:
            return float(container.duration / av.time_base)

        return None

    def report_progress(self, progress_callback, current_second, start_second, end_second, finished=False):
        if progress_callback is None:
            return

        percent = None

        if end_second is not None and end_second > start_second:
            if finished:
                percent = 100.0
            else:
                percent = (current_second - start_second) / (end_second - start_second) * 100.0
                percent = max(0.0, min(100.0, percent))

        progress_callback(
            {
                "percent": percent,
                "current_second": current_second,
                "start_second": start_second,
                "end_second": end_second,
                "finished": finished,
            }
        )

    def check_cancelled(self, cancel_check):
        if cancel_check is not None and cancel_check():
            raise AnalysisCancelledError("Video analysis was cancelled.")

    def handle_scene_cut(self, cut_time, scene_cuts, actor_tracker, log_callback):
        scene_cuts.append(cut_time)
        actor_tracker.reset_tracking()

        self.emit(
            log_callback,
            f"{cut_time:8.3f}s | SCENE CUT -> tracking reset | scene={actor_tracker.scene_id}",
        )

    def scene_cut_frame_size(self, source_width, source_height):
        if source_width <= SCENE_CUT_MAX_WIDTH:
            return source_width, source_height

        scale = SCENE_CUT_MAX_WIDTH / source_width
        width = SCENE_CUT_MAX_WIDTH
        height = max(2, round(source_height * scale))

        # Odd dimensions can trip some pixel format conversions.
        width -= width % 2
        height -= height % 2

        return width, height

    def analyze(
        self,
        video_path,
        start_second=0.0,
        end_second=None,
        log_callback=None,
        progress_callback=None,
        cancel_check=None,
    ):
        video_path = Path(video_path)
        start_second = float(start_second)

        if start_second < 0:
            raise ValueError("Start time cannot be negative.")

        if end_second is not None:
            end_second = float(end_second)

            if end_second <= start_second:
                raise ValueError("End time must be greater than start time.")

        self.check_cancelled(cancel_check)

        actor_tracker = ActorTracker(
            reference_actors=self.reference_actors,
            identity_threshold=self.identity_threshold,
            analysis_fps=self.analysis_fps,
        )

        self.check_cancelled(cancel_check)

        container = av.open(str(video_path))

        results = []
        scene_cuts = []

        progress_end_second = end_second
        last_current_time = start_second

        try:
            video_stream = container.streams.video[0]

            if video_stream.average_rate is None:
                raise ValueError("Could not determine video frame rate.")

            # Default decode is effectively single-threaded for most
            # consumer H.264 encodes (SLICE threading needs multiple slices
            # per frame, which most files don't have). AUTO lets ffmpeg use
            # frame-level threading instead, ~2-3x faster on a multi-core
            # machine with no accuracy impact.
            video_stream.codec_context.thread_type = "AUTO"

            source_frame_rate = float(video_stream.average_rate)
            scene_cut_size = self.scene_cut_frame_size(video_stream.width, video_stream.height)

            if progress_end_second is None:
                progress_end_second = self.get_video_end_second(container, video_stream)

            scene_detector = SceneCutDetector(
                frame_rate=source_frame_rate,
                threshold=self.scene_threshold,
                min_scene_len=self.minimum_scene_length,
            )

            seek_position = int(start_second / float(video_stream.time_base))
            container.seek(seek_position, stream=video_stream, backward=True)

            self.print_start_info(
                source_frame_rate=source_frame_rate,
                start_second=start_second,
                end_second=end_second,
                log_callback=log_callback,
            )

            self.report_progress(
                progress_callback=progress_callback,
                current_second=start_second,
                start_second=start_second,
                end_second=progress_end_second,
            )

            next_sample_time = start_second
            frame_number = 0
            decode_frame_index = 0

            for frame in container.decode(video=0):
                self.check_cancelled(cancel_check)

                if frame.time is None:
                    continue

                current_time = float(frame.time)
                last_current_time = current_time

                if current_time < start_second:
                    continue

                if end_second is not None and current_time > end_second:
                    break

                is_sample_point = current_time >= next_sample_time
                should_process = is_sample_point or (decode_frame_index % SCENE_CUT_FRAME_STRIDE == 0)
                decode_frame_index += 1

                if not should_process:
                    continue

                # Single decode->ndarray conversion per processed frame,
                # reused both for the (downscaled) scene-cut check and, on
                # sample frames, for full-res face detection.
                image = frame.to_ndarray(format="bgr24")

                if scene_cut_size == (frame.width, frame.height):
                    scene_check_image = image
                else:
                    scene_check_image = cv2.resize(image, scene_cut_size, interpolation=cv2.INTER_LINEAR)

                cuts = scene_detector.process_frame(image=scene_check_image, timestamp=current_time)

                for cut_time in cuts:
                    self.handle_scene_cut(cut_time, scene_cuts, actor_tracker, log_callback)

                if not is_sample_point:
                    continue

                self.check_cancelled(cancel_check)

                result = actor_tracker.process_frame(
                    image=image,
                    frame_number=frame_number,
                    timestamp=current_time,
                )

                sample = self.create_sample(result=result, current_time=current_time)
                results.append(sample)

                self.print_sample(sample=sample, log_callback=log_callback)

                self.report_progress(
                    progress_callback=progress_callback,
                    current_second=current_time,
                    start_second=start_second,
                    end_second=progress_end_second,
                )

                frame_number += 1
                next_sample_time += self.sample_interval

                while next_sample_time <= current_time:
                    next_sample_time += self.sample_interval

            # Flush any trailing cut PySceneDetect only reports once no more
            # frames follow it (e.g. a cut a few frames before the very end).
            for cut_time in scene_detector.finish():
                self.handle_scene_cut(cut_time, scene_cuts, actor_tracker, log_callback)

            self.check_cancelled(cancel_check)

        finally:
            container.close()

        tracker_summary = actor_tracker.get_summary()

        actor_positive_samples = sum(1 for sample in results if sample["present_actor_keys"])

        summary = {
            "reference_actor_count": tracker_summary["reference_actor_count"],
            "actor_tracks": tracker_summary["actor_tracks"],
            "confirmed_track_observations": tracker_summary["confirmed_track_observations"],
            "identity_comparisons": tracker_summary["identity_comparisons"],
            "reference_similarity_comparisons": tracker_summary["reference_similarity_comparisons"],
            "tracker_resets": tracker_summary["tracker_resets"],
            "scene_cuts_detected": len(scene_cuts),
            "actor_positive_samples": actor_positive_samples,
            "total_samples": len(results),
        }

        self.report_progress(
            progress_callback=progress_callback,
            current_second=(progress_end_second if progress_end_second is not None else last_current_time),
            start_second=start_second,
            end_second=progress_end_second,
            finished=True,
        )

        return {
            "video_path": str(video_path),
            "reference_actors": self.reference_actors,
            "start_second": start_second,
            "end_second": end_second,
            "sample_interval": self.sample_interval,
            "analysis_fps": self.analysis_fps,
            "source_frame_rate": source_frame_rate,
            "identity_threshold": self.identity_threshold,
            "scene_threshold": self.scene_threshold,
            "minimum_scene_length": self.minimum_scene_length,
            "scene_cuts": scene_cuts,
            "samples": results,
            "summary": summary,
        }

    def create_sample(self, result, current_time):
        actor_track_ids = [
            track["track_key"]
            for track in result["tracks"]
            if track["status"] == "ACTOR" and track["track_key"] is not None
        ]

        return {
            "time_seconds": current_time,
            "scene_id": result["scene_id"],
            "present_actor_keys": ",".join(sorted(result["present_actor_keys"])),
            "actor_track_ids": ",".join(actor_track_ids),
            "tracked_faces": len(result["tracks"]),
        }

    def print_start_info(self, source_frame_rate, start_second, end_second, log_callback):
        self.emit(log_callback)
        self.emit(log_callback, "Scanning video")
        self.emit(log_callback, "--------------")
        self.emit(log_callback, f"Start: {start_second}")

        end_text = "video end" if end_second is None else str(end_second)
        self.emit(log_callback, f"End: {end_text}")

        self.emit(log_callback, f"Sample interval: {self.sample_interval}")
        self.emit(log_callback, f"Analysis FPS: {self.analysis_fps}")
        self.emit(log_callback, f"Source FPS: {source_frame_rate}")
        self.emit(log_callback, f"Identity threshold: {self.identity_threshold}")
        self.emit(log_callback, f"Reference actors: {len(self.reference_actors)}")

        for actor in self.reference_actors:
            self.emit(log_callback, f"  {actor['key']}: {len(actor['reference_paths'])} image(s)")

        self.emit(log_callback, f"Scene threshold: {self.scene_threshold}")
        self.emit(log_callback, f"Minimum scene length: {self.minimum_scene_length}")
        self.emit(log_callback)

    def print_sample(self, sample, log_callback):
        present = sample["present_actor_keys"] or "none"

        self.emit(
            log_callback,
            (
                f"{sample['time_seconds']:8.3f}s | scene={sample['scene_id']} | "
                f"present={present} | tracked_faces={sample['tracked_faces']}"
            ),
        )

    def save_csv(self, analysis_result, output_path):
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w", newline="", encoding="utf-8") as csv_file:
            writer = csv.DictWriter(
                csv_file,
                fieldnames=["time_seconds", "scene_id", "present_actor_keys", "actor_track_ids", "tracked_faces"],
            )

            writer.writeheader()
            writer.writerows(analysis_result["samples"])

        return output_path
