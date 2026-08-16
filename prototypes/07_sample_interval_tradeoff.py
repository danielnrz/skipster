"""
Measure the speed/quality tradeoff of a coarser sample_interval, since
analysis speed was flagged as too slow. Compares 0.25s (current default)
vs 0.5s vs 1.0s against the same clip/actor, using a fresh (uncached) run
each time so the timings are real.

Run: python3 prototypes/07_sample_interval_tradeoff.py
"""

import sys
import time

sys.path.insert(0, ".")

from dotenv import load_dotenv

load_dotenv()

from smartplay.analysis.video_analyzer import VideoAnalyzer
from smartplay.metadata.cast_service import identify_and_fetch_cast
from smartplay.timeline.timeline_builder import build_intervals

VIDEO_PATH = "/home/daniel/Downloads/Tset_Vid_Greys.Anatomy.S09E24.mkv"


def main():
    cast_info = identify_and_fetch_cast(VIDEO_PATH, log_callback=None)
    pompeo = next(m for m in cast_info["cast"] if m["name"] == "Ellen Pompeo")
    reference_actors = [{"key": str(pompeo["person_id"]), "reference_paths": pompeo["portrait_paths"]}]

    for interval in (0.25, 0.5, 1.0):
        analyzer = VideoAnalyzer(reference_actors=reference_actors, sample_interval=interval, identity_threshold=0.30)

        t0 = time.time()
        result = analyzer.analyze(video_path=VIDEO_PATH, start_second=100.0, end_second=260.0)
        elapsed = time.time() - t0

        intervals = build_intervals(
            samples=result["samples"],
            actor_key=str(pompeo["person_id"]),
            sample_interval=result["sample_interval"],
            max_gap_seconds=0.50,
            pre_roll_seconds=0.25,
            post_roll_seconds=0.50,
        )

        total_ms = sum(i["end_ms"] - i["start_ms"] for i in intervals)
        print(
            f"interval={interval:.2f}s  elapsed={elapsed:5.1f}s  samples={len(result['samples']):4d}  "
            f"segments={len(intervals):2d}  total_screen_time={total_ms/1000:.1f}s"
        )
        for i in intervals:
            print(f"    {i['start_ms']/1000:6.1f}s -> {i['end_ms']/1000:6.1f}s")


if __name__ == "__main__":
    main()
