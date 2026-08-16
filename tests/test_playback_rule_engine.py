from smartplay.rules.playback_rule_engine import PlaybackRuleEngine


def test_normal_rate_when_no_actor_present():
    engine = PlaybackRuleEngine()
    assert engine.get_rate_for_time(5000) == 1.0
    assert engine.is_actor_present(5000) is False


def test_actor_rate_applies_inside_interval():
    engine = PlaybackRuleEngine()
    engine.set_actor_config("actor_a", [(1000, 5000)], rate=2.0, name="Actor A")

    assert engine.get_rate_for_time(500) == 1.0  # before the interval
    assert engine.get_rate_for_time(1000) == 2.0  # interval start is inclusive
    assert engine.get_rate_for_time(3000) == 2.0  # inside the interval
    assert engine.get_rate_for_time(5000) == 1.0  # interval end is exclusive
    assert engine.is_actor_present(3000) is True


def test_slowest_rate_wins_when_actors_overlap():
    engine = PlaybackRuleEngine()
    engine.set_actor_config("fast_actor", [(1000, 5000)], rate=3.0, name="Fast Actor")
    engine.set_actor_config("slow_actor", [(2000, 4000)], rate=1.5, name="Slow Actor")

    # Only the fast actor is on screen here.
    assert engine.get_rate_for_time(1500) == 3.0

    # Both actors overlap here, so the slower rate should win.
    assert engine.get_rate_for_time(3000) == 1.5

    names = engine.get_present_actor_names(3000)
    assert set(names) == {"Fast Actor", "Slow Actor"}


def test_clear_removes_all_actor_configs():
    engine = PlaybackRuleEngine()
    engine.set_actor_config("actor_a", [(0, 1000)], rate=2.0, name="Actor A")
    engine.clear()

    assert engine.get_rate_for_time(500) == 1.0
    assert engine.present_actor_keys_at(500) == []
