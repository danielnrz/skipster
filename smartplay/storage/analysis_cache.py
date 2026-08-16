import hashlib
import json
import os
import shutil
from pathlib import Path

import numpy as np

CACHE_SCHEMA_VERSION = 2
ANALYSIS_PIPELINE_VERSION = 2

VIDEO_HASH_CHUNK_SIZE = 1024 * 1024

# Analysis results have no expiry date, so without a cap the cache directory
# just grows forever. 5 GB is a reasonable default for a personal project;
# oldest entries (by when they were written) are deleted first.
DEFAULT_MAX_CACHE_BYTES = 5 * 1024 * 1024 * 1024


class AnalysisCache:
    def __init__(self, cache_root=None, max_cache_bytes=DEFAULT_MAX_CACHE_BYTES):
        if cache_root is None:
            xdg_cache_home = os.environ.get("XDG_CACHE_HOME")

            if xdg_cache_home:
                base_cache_dir = Path(xdg_cache_home)
            else:
                base_cache_dir = Path.home() / ".cache"

            cache_root = base_cache_dir / "smartplay" / "analysis"

        self.cache_root = Path(cache_root)
        self.max_cache_bytes = max_cache_bytes

    def hash_file(self, file_path):
        file_path = Path(file_path)
        hasher = hashlib.sha256()

        with open(file_path, "rb") as file_handle:
            while True:
                data = file_handle.read(1024 * 1024)

                if not data:
                    break

                hasher.update(data)

        return hasher.hexdigest()

    def fingerprint_reference(self, reference_path):
        reference_path = Path(reference_path)

        if not reference_path.exists():
            raise FileNotFoundError(f"Reference image does not exist: {reference_path}")

        stat = reference_path.stat()

        return {
            "size_bytes": stat.st_size,
            "sha256": self.hash_file(reference_path),
        }

    def fingerprint_reference_actors(self, reference_actors):
        actor_fingerprints = []

        for actor in reference_actors:
            image_fingerprints = sorted(
                (self.fingerprint_reference(path) for path in actor["reference_paths"]),
                key=lambda item: (item["sha256"], item["size_bytes"]),
            )

            actor_fingerprints.append({"key": str(actor["key"]), "images": image_fingerprints})

        # Actor order should not change the cache key.
        actor_fingerprints.sort(key=lambda item: item["key"])

        return actor_fingerprints

    def fingerprint_video(self, video_path):
        # Fast heuristic fingerprint (position 0/middle/end + size + mtime),
        # not a full-file hash -- deliberate speed tradeoff for large video files.
        video_path = Path(video_path)

        if not video_path.exists():
            raise FileNotFoundError(f"Video does not exist: {video_path}")

        stat = video_path.stat()
        file_size = stat.st_size

        positions = [0]

        if file_size > 0:
            middle_position = max(0, (file_size // 2) - (VIDEO_HASH_CHUNK_SIZE // 2))
            end_position = max(0, file_size - VIDEO_HASH_CHUNK_SIZE)
            positions.extend([middle_position, end_position])

        positions = sorted(set(positions))

        hasher = hashlib.sha256()

        with open(video_path, "rb") as file_handle:
            for position in positions:
                file_handle.seek(position)
                data = file_handle.read(VIDEO_HASH_CHUNK_SIZE)

                hasher.update(str(position).encode("ascii"))
                hasher.update(b":")
                hasher.update(data)

        return {
            "size_bytes": file_size,
            "mtime_ns": stat.st_mtime_ns,
            "sample_sha256": hasher.hexdigest(),
        }

    def get_detection_size(self):
        value = os.environ.get("SMARTPLAY_FACE_DET_SIZE")

        if value is None:
            return 320

        value = value.strip().lower()

        if value == "auto":
            return "auto"

        try:
            detection_size = int(value)
        except ValueError:
            raise ValueError("SMARTPLAY_FACE_DET_SIZE must be an integer or 'auto'.")

        if detection_size <= 0:
            raise ValueError("SMARTPLAY_FACE_DET_SIZE must be greater than zero.")

        return detection_size

    def build_descriptor(
        self,
        video_path,
        reference_actors,
        sample_interval,
        identity_threshold,
        scene_threshold,
        minimum_scene_length,
        start_second=0.0,
        end_second=None,
    ):
        return {
            "cache_schema_version": CACHE_SCHEMA_VERSION,
            "analysis_pipeline_version": ANALYSIS_PIPELINE_VERSION,
            "video": self.fingerprint_video(video_path),
            "reference_actors": self.fingerprint_reference_actors(reference_actors),
            "settings": {
                "sample_interval": float(sample_interval),
                "identity_threshold": float(identity_threshold),
                "scene_threshold": float(scene_threshold),
                "minimum_scene_length": float(minimum_scene_length),
                "start_second": float(start_second),
                "end_second": None if end_second is None else float(end_second),
                "face_detection_size": self.get_detection_size(),
            },
        }

    def build_cache_key(
        self,
        video_path,
        reference_actors,
        sample_interval,
        identity_threshold,
        scene_threshold,
        minimum_scene_length,
        start_second=0.0,
        end_second=None,
    ):
        descriptor = self.build_descriptor(
            video_path=video_path,
            reference_actors=reference_actors,
            sample_interval=sample_interval,
            identity_threshold=identity_threshold,
            scene_threshold=scene_threshold,
            minimum_scene_length=minimum_scene_length,
            start_second=start_second,
            end_second=end_second,
        )

        encoded = json.dumps(descriptor, sort_keys=True, separators=(",", ":")).encode("utf-8")
        cache_key = hashlib.sha256(encoded).hexdigest()

        return cache_key, descriptor

    def get_entry_dir(self, cache_key):
        return self.cache_root / cache_key

    def has(self, cache_key):
        entry_dir = self.get_entry_dir(cache_key)
        metadata_path = entry_dir / "metadata.json"
        samples_path = entry_dir / "samples.npz"

        return metadata_path.exists() and samples_path.exists()

    def save(self, cache_key, descriptor, analysis_result):
        entry_dir = self.get_entry_dir(cache_key)
        entry_dir.mkdir(parents=True, exist_ok=True)

        metadata_path = entry_dir / "metadata.json"
        samples_path = entry_dir / "samples.npz"

        samples = analysis_result.get("samples", [])

        time_seconds = np.array([sample["time_seconds"] for sample in samples], dtype=np.float64)
        scene_id = np.array([sample["scene_id"] for sample in samples], dtype=np.int32)
        present_actor_keys = np.array([sample["present_actor_keys"] for sample in samples], dtype=np.str_)
        actor_track_ids = np.array([sample["actor_track_ids"] for sample in samples], dtype=np.str_)
        tracked_faces = np.array([sample["tracked_faces"] for sample in samples], dtype=np.int32)

        temporary_samples_path = entry_dir / "samples.npz.tmp"

        with open(temporary_samples_path, "wb") as file_handle:
            np.savez_compressed(
                file_handle,
                time_seconds=time_seconds,
                scene_id=scene_id,
                present_actor_keys=present_actor_keys,
                actor_track_ids=actor_track_ids,
                tracked_faces=tracked_faces,
            )

        temporary_samples_path.replace(samples_path)

        analysis_metadata = {key: value for key, value in analysis_result.items() if key != "samples"}

        metadata = {
            "cache_key": cache_key,
            "cache_schema_version": CACHE_SCHEMA_VERSION,
            "analysis_pipeline_version": ANALYSIS_PIPELINE_VERSION,
            "descriptor": descriptor,
            "analysis_result": analysis_metadata,
        }

        temporary_metadata_path = entry_dir / "metadata.json.tmp"

        with open(temporary_metadata_path, "w", encoding="utf-8") as json_file:
            json.dump(metadata, json_file, indent=2, sort_keys=True)

        temporary_metadata_path.replace(metadata_path)

        self.evict_oldest_if_over_budget()

        return entry_dir

    def entry_dirs(self):
        if not self.cache_root.exists():
            return []

        return [path for path in self.cache_root.iterdir() if path.is_dir()]

    def dir_size(self, path):
        return sum(file_path.stat().st_size for file_path in path.rglob("*") if file_path.is_file())

    def evict_oldest_if_over_budget(self):
        """Delete the oldest-written cache entries until total size is back
        under max_cache_bytes. "Oldest" is by directory modification time,
        i.e. when an entry was last written, not when it was last read --
        simple to reason about, though it means a cache entry you keep
        re-loading but never re-analyzing can still get evicted eventually.
        """
        if self.max_cache_bytes is None:
            return

        entries = [(path, self.dir_size(path), path.stat().st_mtime) for path in self.entry_dirs()]
        total_bytes = sum(size for _, size, _ in entries)

        if total_bytes <= self.max_cache_bytes:
            return

        entries.sort(key=lambda entry: entry[2])  # oldest first

        for path, size, _ in entries:
            if total_bytes <= self.max_cache_bytes:
                break

            shutil.rmtree(path, ignore_errors=True)
            total_bytes -= size

    def load(self, cache_key):
        if not self.has(cache_key):
            return None

        entry_dir = self.get_entry_dir(cache_key)
        metadata_path = entry_dir / "metadata.json"
        samples_path = entry_dir / "samples.npz"

        with open(metadata_path, "r", encoding="utf-8") as json_file:
            metadata = json.load(json_file)

        if metadata.get("cache_key") != cache_key:
            raise ValueError("Cache key does not match metadata.")

        if metadata.get("cache_schema_version") != CACHE_SCHEMA_VERSION:
            return None

        if metadata.get("analysis_pipeline_version") != ANALYSIS_PIPELINE_VERSION:
            return None

        with np.load(samples_path, allow_pickle=False) as arrays:
            sample_count = len(arrays["time_seconds"])
            samples = []

            for index in range(sample_count):
                samples.append(
                    {
                        "time_seconds": float(arrays["time_seconds"][index]),
                        "scene_id": int(arrays["scene_id"][index]),
                        "present_actor_keys": str(arrays["present_actor_keys"][index]),
                        "actor_track_ids": str(arrays["actor_track_ids"][index]),
                        "tracked_faces": int(arrays["tracked_faces"][index]),
                    }
                )

        analysis_result = dict(metadata["analysis_result"])
        analysis_result["samples"] = samples

        return analysis_result
