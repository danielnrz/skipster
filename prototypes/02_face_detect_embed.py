"""
Phase 0, step 4: InsightFace (SCRFD detector + ArcFace embedder, buffalo_l)
running on frames sampled from the real test file, on GPU (CUDAExecutionProvider).

Run: python3 prototypes/02_face_detect_embed.py /path/to/video.mkv
"""

import sys
import time

import cv2
from insightface.app import FaceAnalysis

sys.path.insert(0, ".")
from prototypes.frame_sampling_lib import sample_frames  # noqa: E402


def main():
    if len(sys.argv) < 2:
        print("usage: python3 02_face_detect_embed.py /path/to/video.mkv")
        sys.exit(1)

    path = sys.argv[1]

    print("loading buffalo_l (detector=SCRFD, recognizer=ArcFace)...")
    app = FaceAnalysis(name="buffalo_l", providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
    app.prepare(ctx_id=0, det_size=(640, 640))

    total_faces = 0
    frames_with_faces = 0
    n_sampled = 0
    t0 = time.time()

    # skip the first ~2 minutes (title cards / recap) toward a scene likely to have people
    for frame_idx, t_s, frame in sample_frames(path, interval_ms=1000, start_ms=120_000):
        n_sampled += 1
        faces = app.get(frame)
        if faces:
            frames_with_faces += 1
            total_faces += len(faces)
            best = max(faces, key=lambda f: f.det_score)
            print(
                f"[t={t_s:6.1f}s] {len(faces)} face(s), best det_score={best.det_score:.3f}, "
                f"embedding shape={best.normed_embedding.shape}"
            )
        if n_sampled >= 120:  # ~2 minutes of sampled frames
            break

    elapsed = time.time() - t0
    print(
        f"\nsampled {n_sampled} frames in {elapsed:.1f}s ({n_sampled/elapsed:.2f} frames/s), "
        f"faces found in {frames_with_faces}/{n_sampled} frames, {total_faces} total detections"
    )


if __name__ == "__main__":
    main()
