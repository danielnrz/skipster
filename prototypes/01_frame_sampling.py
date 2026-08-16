"""
Phase 0, step 3: prove the analysis decode path is fully independent of the
libVLC player (separate OpenCV VideoCapture, no vlc.Instance involved here).

Also establishes the sampling helper used by later analysis prototypes:
grab one frame every `interval_ms` rather than every frame.

Run: python3 prototypes/01_frame_sampling.py /path/to/video.mkv
"""

import sys

sys.path.insert(0, ".")
from prototypes.frame_sampling_lib import sample_frames  # noqa: E402


def main():
    if len(sys.argv) < 2:
        print("usage: python3 01_frame_sampling.py /path/to/video.mkv")
        sys.exit(1)

    path = sys.argv[1]
    count = 0
    for frame_idx, t_s, frame in sample_frames(path, interval_ms=500):
        count += 1
        if count % 20 == 0:
            print(f"[sample {count}] frame={frame_idx} t={t_s:.1f}s shape={frame.shape}")
        if count >= 200:  # cap for the smoke test, ~100s of video
            break


if __name__ == "__main__":
    main()
