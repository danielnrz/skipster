"""
End-to-end smoke test of the ported pipeline: VideoAnalyzer (PyAV decode +
SceneCutDetector + ActorTracker/ByteTrack + FaceEngine) -> AnalysisRunner
(cache) -> timeline_builder, using a real TMDB portrait as the sole
reference image, against a slice of the real test episode.

Run: python3 prototypes/04_full_pipeline_test.py
"""

import sys
import time

sys.path.insert(0, "src" if False else ".")

from smartplay.analysis.analysis_runner import AnalysisRunner
from smartplay.analysis.video_analyzer import VideoAnalyzer
from smartplay.storage.analysis_cache import AnalysisCache
from smartplay.timeline.timeline_builder import build_intervals

VIDEO_PATH = "/home/daniel/Downloads/Tset_Vid_Greys.Anatomy.S09E24.mkv"
REFERENCE_PATH = "/tmp/ref_9280.jpg"  # Ellen Pompeo / Meredith Grey, from prototype 03


def log(message):
    print(message)


def progress(data):
    percent = data.get("percent")
    if percent is not None and data["current_second"] % 5 < 0.3:
        print(f"  progress: {percent:.1f}%")


def main():
    analyzer = VideoAnalyzer(
        reference_paths=[REFERENCE_PATH],
        reference_face_number=1,
        sample_interval=0.25,
        identity_threshold=0.30,
    )

    cache = AnalysisCache()
    runner = AnalysisRunner(analyzer=analyzer, cache=cache)

    t0 = time.time()
    result = runner.analyze_or_load(
        video_path=VIDEO_PATH,
        start_second=100.0,
        end_second=260.0,
        log_callback=None,
        progress_callback=progress,
    )
    elapsed = time.time() - t0

    analysis_result = result["analysis_result"]
    samples = analysis_result["samples"]

    print(f"\ncache_hit={result['cache_hit']} elapsed={elapsed:.1f}s samples={len(samples)}")
    print("summary:", analysis_result["summary"])

    intervals = build_intervals(
        samples=samples,
        threshold=analysis_result["identity_threshold"],
        sample_interval=analysis_result["sample_interval"],
        max_gap_seconds=0.50,
        pre_roll_seconds=0.25,
        post_roll_seconds=0.50,
    )

    print(f"\n{len(intervals)} actor-presence interval(s):")
    for interval in intervals:
        print(f"  {interval['start_seconds']:.1f}s -> {interval['end_seconds']:.1f}s (matches={interval['match_count']})")


if __name__ == "__main__":
    main()
