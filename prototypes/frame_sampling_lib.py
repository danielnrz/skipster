"""Shared frame-sampling helper used by Phase 0 prototypes."""

import cv2


def sample_frames(path: str, interval_ms: int = 500, start_ms: int = 0):
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise RuntimeError(f"could not open {path}")

    fps = cap.get(cv2.CAP_PROP_FPS)
    step_frames = max(1, round(fps * interval_ms / 1000))
    frame_idx = round(fps * start_ms / 1000)

    while True:
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ok, frame = cap.read()
        if not ok:
            break
        yield frame_idx, frame_idx / fps, frame
        frame_idx += step_frames

    cap.release()
