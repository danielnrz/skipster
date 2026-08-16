from smartplay.timeline.timeline_builder import build_intervals, sample_has_actor


def make_sample(time_seconds, present_actor_keys=""):
    return {"time_seconds": time_seconds, "present_actor_keys": present_actor_keys}


def test_sample_has_actor_checks_membership():
    sample = make_sample(1.0, "actor_a,actor_b")
    assert sample_has_actor(sample, "actor_a") is True
    assert sample_has_actor(sample, "actor_c") is False
    assert sample_has_actor(make_sample(1.0, ""), "actor_a") is False


def test_build_intervals_returns_nothing_when_actor_never_present():
    samples = [make_sample(t) for t in (0.0, 1.0, 2.0)]
    intervals = build_intervals(samples, actor_key="actor_a")
    assert intervals == []


def test_build_intervals_groups_consecutive_samples():
    samples = [
        make_sample(0.0, "actor_a"),
        make_sample(1.0, "actor_a"),
        make_sample(2.0, "actor_a"),
    ]
    intervals = build_intervals(
        samples, actor_key="actor_a", sample_interval=1.0, pre_roll_seconds=0, post_roll_seconds=0
    )

    assert len(intervals) == 1
    assert intervals[0]["start_ms"] == 0
    assert intervals[0]["end_ms"] == 2500  # last sample (2.0s) plus half a sample interval


def test_build_intervals_bridges_short_gaps():
    # actor_a appears, leaves for 2 seconds, then comes back
    samples = [
        make_sample(0.0, "actor_a"),
        make_sample(1.0, "actor_a"),
        make_sample(2.0, ""),
        make_sample(3.0, ""),
        make_sample(4.0, "actor_a"),
    ]
    intervals = build_intervals(
        samples, actor_key="actor_a", sample_interval=1.0, max_gap_seconds=5.0, pre_roll_seconds=0, post_roll_seconds=0
    )

    # the 2 second gap should be bridged into a single interval
    assert len(intervals) == 1


def test_build_intervals_keeps_far_apart_appearances_separate():
    samples = [
        make_sample(0.0, "actor_a"),
        make_sample(1.0, "actor_a"),
        make_sample(20.0, "actor_a"),
        make_sample(21.0, "actor_a"),
    ]
    intervals = build_intervals(
        samples, actor_key="actor_a", sample_interval=1.0, max_gap_seconds=5.0, pre_roll_seconds=0, post_roll_seconds=0
    )

    assert len(intervals) == 2


def test_build_intervals_only_matches_requested_actor():
    samples = [
        make_sample(0.0, "actor_a"),
        make_sample(1.0, "actor_b"),
    ]
    intervals_a = build_intervals(samples, actor_key="actor_a", sample_interval=1.0)
    intervals_b = build_intervals(samples, actor_key="actor_b", sample_interval=1.0)

    assert len(intervals_a) == 1
    assert len(intervals_b) == 1
