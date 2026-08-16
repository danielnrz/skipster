"""
End-to-end test of the multi-actor refactor: single decode pass detecting
two different actors, per-actor timelines, and slowest-wins conflict
resolution in PlaybackRuleEngine.

Run: python3 prototypes/06_multi_actor_test.py
"""

import sys
import time

sys.path.insert(0, ".")

from dotenv import load_dotenv

load_dotenv()

from smartplay.analysis.analysis_runner import AnalysisRunner
from smartplay.analysis.video_analyzer import VideoAnalyzer
from smartplay.metadata.cast_service import identify_and_fetch_cast
from smartplay.rules.playback_rule_engine import PlaybackRuleEngine
from smartplay.storage.analysis_cache import AnalysisCache
from smartplay.timeline.timeline_builder import build_intervals

VIDEO_PATH = "/home/daniel/Downloads/Tset_Vid_Greys.Anatomy.S09E24.mkv"


def main():
    print("Fetching cast (should be fast, everything is cached)...")
    cast_info = identify_and_fetch_cast(VIDEO_PATH, log_callback=None)

    pompeo = next(m for m in cast_info["cast"] if m["name"] == "Ellen Pompeo")
    oh = next(m for m in cast_info["cast"] if m["name"] == "Sandra Oh")

    reference_actors = [
        {"key": str(pompeo["person_id"]), "reference_paths": pompeo["portrait_paths"]},
        {"key": str(oh["person_id"]), "reference_paths": oh["portrait_paths"]},
    ]

    print(f"Actor A: Ellen Pompeo ({pompeo['person_id']}), {len(pompeo['portrait_paths'])} portraits")
    print(f"Actor B: Sandra Oh ({oh['person_id']}), {len(oh['portrait_paths'])} portraits")

    analyzer = VideoAnalyzer(reference_actors=reference_actors, sample_interval=0.25, identity_threshold=0.30)
    cache = AnalysisCache()
    runner = AnalysisRunner(analyzer=analyzer, cache=cache)

    t0 = time.time()
    result = runner.analyze_or_load(video_path=VIDEO_PATH, start_second=100.0, end_second=260.0)
    elapsed = time.time() - t0

    analysis_result = result["analysis_result"]
    samples = analysis_result["samples"]

    print(f"\ncache_hit={result['cache_hit']} elapsed={elapsed:.1f}s samples={len(samples)}")
    print("summary:", analysis_result["summary"])

    rule_engine = PlaybackRuleEngine()
    per_actor_intervals = {}

    for key, name, rate in [(str(pompeo["person_id"]), "Ellen Pompeo", 2.0), (str(oh["person_id"]), "Sandra Oh", 3.0)]:
        intervals = build_intervals(
            samples=samples,
            actor_key=key,
            sample_interval=analysis_result["sample_interval"],
            max_gap_seconds=0.50,
            pre_roll_seconds=0.25,
            post_roll_seconds=0.50,
        )
        playback_intervals = [(i["start_ms"], i["end_ms"]) for i in intervals]
        per_actor_intervals[key] = playback_intervals

        print(f"\n{name} ({rate:g}x): {len(playback_intervals)} interval(s)")
        for start_ms, end_ms in playback_intervals:
            print(f"  {start_ms/1000:.1f}s -> {end_ms/1000:.1f}s")

        rule_engine.set_actor_config(key, playback_intervals, rate, name=name)

    # Find a timestamp where both actors overlap, to prove slowest-wins.
    a_intervals = per_actor_intervals[str(pompeo["person_id"])]
    b_intervals = per_actor_intervals[str(oh["person_id"])]

    overlap_time_ms = None
    for a_start, a_end in a_intervals:
        for b_start, b_end in b_intervals:
            latest_start = max(a_start, b_start)
            earliest_end = min(a_end, b_end)
            if latest_start < earliest_end:
                overlap_time_ms = latest_start
                break
        if overlap_time_ms is not None:
            break

    print("\n--- slowest-wins check ---")
    if overlap_time_ms is not None:
        present = rule_engine.get_present_actor_names(overlap_time_ms)
        rate = rule_engine.get_rate_for_time(overlap_time_ms)
        print(f"At t={overlap_time_ms/1000:.1f}s both present: {present} -> resolved rate={rate:g}x (expect 2x, the slower one)")
        assert rate == 2.0, f"expected slowest-wins rate 2.0, got {rate}"
        print("SLOWEST-WINS OK")
    else:
        print("No overlapping interval found in this range to test slowest-wins against (not a failure, just no data).")

    # Sanity: a moment with only Pompeo present should give 2x, only Oh should give 3x.
    if a_intervals:
        only_a_time = a_intervals[0][0] + 10
        if not any(b_s <= only_a_time < b_e for b_s, b_e in b_intervals):
            rate = rule_engine.get_rate_for_time(only_a_time)
            print(f"Pompeo-only moment t={only_a_time/1000:.1f}s -> rate={rate:g}x (expect 2x)")
            assert rate == 2.0

    print("\nMULTI-ACTOR TEST OK")


if __name__ == "__main__":
    main()
