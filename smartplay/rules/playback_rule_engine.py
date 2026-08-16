class PlaybackRuleEngine:
    """Resolves the desired playback rate from per-actor presence intervals.

    When multiple selected actors are on screen at once, the slowest
    (most conservative) of their rates wins -- this avoids an actor picked
    for normal-speed viewing getting unintentionally sped up just because
    someone else in the scene was picked for 3x.
    """

    def __init__(self):
        self.actor_configs = {}
        self.normal_rate = 1.0

    def set_actor_config(self, key, intervals, rate, name=None):
        self.actor_configs[key] = {"intervals": intervals, "rate": rate, "name": name or key}

    def clear(self):
        self.actor_configs = {}

    def present_actor_keys_at(self, time_ms):
        present = []

        for key, config in self.actor_configs.items():
            for start_ms, end_ms in config["intervals"]:
                if start_ms <= time_ms < end_ms:
                    present.append(key)
                    break

        return present

    def is_actor_present(self, time_ms):
        return bool(self.present_actor_keys_at(time_ms))

    def get_rate_for_time(self, time_ms):
        present = self.present_actor_keys_at(time_ms)

        if not present:
            return self.normal_rate

        return min(self.actor_configs[key]["rate"] for key in present)

    def get_present_actor_names(self, time_ms):
        present = self.present_actor_keys_at(time_ms)
        return [self.actor_configs[key]["name"] for key in present]
