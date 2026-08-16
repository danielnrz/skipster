import cv2
import numpy as np
import supervision as sv

from trackers import ByteTrackTracker

from smartplay.faces.face_engine import FaceEngine
from smartplay.faces.reference_validator import pick_best_face


class ActorTracker:
    """Tracks faces across sampled frames and matches confirmed tracks
    against a set of reference actors (not just a single one).

    `reference_actors` is a list of {"key": str, "reference_paths": [...]}.
    A track is matched to at most one actor -- the single best-scoring
    reference across all actors -- since a face belongs to one person.
    """

    def __init__(self, reference_actors, identity_threshold=0.30, analysis_fps=4.0):
        self.face_engine = FaceEngine()
        self.identity_threshold = identity_threshold
        self.analysis_fps = analysis_fps

        self.scene_id = 0
        self.tracker_resets = 0
        self.actor_track_keys = set()

        self.minimum_negative_checks = 3
        self.negative_recheck_frames = 4

        self.tracker = self.create_tracker()
        self.track_identities = {}

        self.identity_comparisons = 0
        self.reference_similarity_comparisons = 0
        self.confirmed_track_observations = 0

        self.reference_actors = self.normalize_reference_actors(reference_actors)
        self.actor_reference_embeddings = self.load_all_reference_embeddings(self.reference_actors)

    def normalize_reference_actors(self, reference_actors):
        actors = []

        for actor in reference_actors:
            key = str(actor["key"]).strip()
            paths = [str(path).strip() for path in actor["reference_paths"] if str(path).strip()]

            if key and paths:
                actors.append({"key": key, "reference_paths": paths})

        if not actors:
            raise ValueError("At least one reference actor with reference images is required.")

        return actors

    def create_tracker(self):
        return ByteTrackTracker(
            frame_rate=self.analysis_fps,
            track_activation_threshold=0.60,
            high_conf_det_threshold=0.60,
            # 1, not ByteTrack's default 2+: our "frames" are sparse
            # samples (0.25-1s apart), not consecutive video frames. At
            # anything coarser than ~0.25s, a face moves too far between
            # samples for IOU to link 2 in a row, so tracks got stuck
            # "PENDING" forever and were silently never identity-checked.
            minimum_consecutive_frames=1,
            minimum_iou_threshold=0.10,
        )

    def reset_tracking(self):
        self.scene_id += 1
        self.tracker_resets += 1

        self.tracker = self.create_tracker()

        # A new ByteTrack instance can reuse track IDs from the previous shot.
        self.track_identities = {}

    def load_all_reference_embeddings(self, reference_actors):
        embeddings = {}

        for actor in reference_actors:
            embeddings[actor["key"]] = [
                self.load_reference_embedding(path) for path in actor["reference_paths"]
            ]

        return embeddings

    def load_reference_embedding(self, image_path):
        image = cv2.imread(str(image_path))

        if image is None:
            raise ValueError(f"Could not read reference image: {image_path}")

        faces = self.face_engine.detect_faces(image)
        face = pick_best_face(faces)

        if face is None:
            raise ValueError(f"No face found in reference image: {image_path}")

        embedding = self.face_engine.get_embedding(image, face)

        if embedding is None:
            raise ValueError(f"Could not create reference embedding for: {image_path}")

        return embedding

    def make_detections(self, faces):
        if not faces:
            return sv.Detections(
                xyxy=np.empty((0, 4), dtype=np.float32),
                confidence=np.empty((0,), dtype=np.float32),
            )

        boxes = [face.bbox.astype(np.float32) for face in faces]
        confidences = [float(face.det_score) for face in faces]

        return sv.Detections(
            xyxy=np.array(boxes, dtype=np.float32),
            confidence=np.array(confidences, dtype=np.float32),
        )

    def calculate_iou(self, box_a, box_b):
        x1 = max(box_a[0], box_b[0])
        y1 = max(box_a[1], box_b[1])
        x2 = min(box_a[2], box_b[2])
        y2 = min(box_a[3], box_b[3])

        intersection_width = max(0, x2 - x1)
        intersection_height = max(0, y2 - y1)
        intersection_area = intersection_width * intersection_height

        area_a = max(0, box_a[2] - box_a[0]) * max(0, box_a[3] - box_a[1])
        area_b = max(0, box_b[2] - box_b[0]) * max(0, box_b[3] - box_b[1])

        union_area = area_a + area_b - intersection_area

        if union_area <= 0:
            return 0.0

        return intersection_area / union_area

    def find_matching_face(self, tracked_box, faces):
        best_face = None
        best_iou = 0.0

        for face in faces:
            iou = self.calculate_iou(tracked_box, face.bbox)

            if iou > best_iou:
                best_iou = iou
                best_face = face

        if best_iou < 0.30:
            return None

        return best_face

    def create_track_state(self):
        return {
            "status": "UNKNOWN",
            "matched_actor_key": None,
            "best_similarity": None,
            "checks": 0,
            "last_check_frame": -1000,
        }

    def compare_with_references(self, embedding):
        """Best (actor_key, similarity) across every reference actor."""
        best_key = None
        best_similarity = None

        for actor_key, reference_embeddings in self.actor_reference_embeddings.items():
            for reference_embedding in reference_embeddings:
                similarity = self.face_engine.compare_embeddings(reference_embedding, embedding)
                self.reference_similarity_comparisons += 1

                if best_similarity is None or similarity > best_similarity:
                    best_similarity = similarity
                    best_key = actor_key

        return best_similarity, best_key

    def check_identity(self, image, face, state, frame_number):
        embedding = self.face_engine.get_embedding(image, face)

        if embedding is None:
            return None

        similarity, actor_key = self.compare_with_references(embedding)

        # One video face was checked.
        self.identity_comparisons += 1

        state["checks"] += 1
        state["last_check_frame"] = frame_number

        best_similarity = state["best_similarity"]

        if best_similarity is None or similarity > best_similarity:
            state["best_similarity"] = similarity

        if similarity >= self.identity_threshold:
            state["status"] = "ACTOR"
            state["matched_actor_key"] = actor_key
        elif state["status"] == "UNKNOWN" and state["checks"] >= self.minimum_negative_checks:
            state["status"] = "OTHER"

        return similarity

    def process_frame(self, image, frame_number, timestamp):
        faces = self.face_engine.detect_faces(image)
        detections = self.make_detections(faces)
        tracked = self.tracker.update(detections, timestamp=timestamp)

        results = []
        present_actor_keys = set()

        if tracked.tracker_id is None:
            return {
                "scene_id": self.scene_id,
                "present_actor_keys": present_actor_keys,
                "tracks": results,
            }

        for index in range(len(tracked)):
            track_id = int(tracked.tracker_id[index])
            tracked_box = tracked.xyxy[index]

            if track_id < 0:
                # ByteTrack always reports -1 on a detection's first
                # appearance (it only confirms an ID once matched again on
                # a *later* call) -- at sparse sampling a face is often
                # only ever seen once before a scene cut resets tracking,
                # so waiting for confirmation would mean never checking it
                # at all. Check identity directly instead; we just can't
                # accumulate persistent per-track state (no stable key yet).
                status = "PENDING"
                matched_actor_key = None

                matching_face = self.find_matching_face(tracked_box, faces)

                if matching_face is not None:
                    temp_state = self.create_track_state()
                    self.check_identity(image, matching_face, temp_state, frame_number)

                    if temp_state["status"] == "ACTOR":
                        status = "ACTOR"
                        matched_actor_key = temp_state["matched_actor_key"]
                        present_actor_keys.add(matched_actor_key)

                results.append(
                    {
                        "scene_id": self.scene_id,
                        "track_id": track_id,
                        "track_key": None,
                        "status": status,
                        "matched_actor_key": matched_actor_key,
                        "box": tracked_box,
                    }
                )
                continue

            track_key = (self.scene_id, track_id)
            self.confirmed_track_observations += 1

            if track_id not in self.track_identities:
                self.track_identities[track_id] = self.create_track_state()

            state = self.track_identities[track_id]

            should_check = False

            if state["status"] == "UNKNOWN":
                should_check = True
            elif state["status"] == "OTHER":
                frames_since_check = frame_number - state["last_check_frame"]

                if frames_since_check >= self.negative_recheck_frames:
                    should_check = True

            if should_check:
                matching_face = self.find_matching_face(tracked_box, faces)

                if matching_face is not None:
                    self.check_identity(image, matching_face, state, frame_number)

            if state["status"] == "ACTOR":
                self.actor_track_keys.add(track_key)
                present_actor_keys.add(state["matched_actor_key"])

            results.append(
                {
                    "scene_id": self.scene_id,
                    "track_id": track_id,
                    "track_key": f"{self.scene_id}:{track_id}",
                    "status": state["status"],
                    "matched_actor_key": state["matched_actor_key"],
                    "box": tracked_box,
                }
            )

        return {
            "scene_id": self.scene_id,
            "present_actor_keys": present_actor_keys,
            "tracks": results,
        }

    def get_summary(self):
        actor_tracks = [f"{scene_id}:{track_id}" for scene_id, track_id in sorted(self.actor_track_keys)]

        return {
            "actor_tracks": actor_tracks,
            "confirmed_track_observations": self.confirmed_track_observations,
            "identity_comparisons": self.identity_comparisons,
            "reference_similarity_comparisons": self.reference_similarity_comparisons,
            "reference_actor_count": len(self.reference_actors),
            "tracker_resets": self.tracker_resets,
            "scene_id": self.scene_id,
        }
