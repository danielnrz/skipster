def sample_has_actor(sample, actor_key):
    present_actor_keys = sample.get("present_actor_keys", "")

    if not present_actor_keys:
        return False

    return actor_key in present_actor_keys.split(",")


def build_intervals(
    samples,
    actor_key,
    sample_interval=1.0,
    max_gap_seconds=1.1,
    pre_roll_seconds=0.5,
    post_roll_seconds=1.0,
):
    """Build merged, padded playback intervals for one actor from samples.

    Called once per selected actor -- samples come from a single shared
    analysis pass (see ActorTracker), so this is just filtering + interval
    logic, not re-running detection.
    """
    matching_times = sorted(
        float(sample["time_seconds"]) for sample in samples if sample_has_actor(sample, actor_key)
    )

    if not matching_times:
        return []

    half_interval = sample_interval / 2
    raw_intervals = []

    start_time = max(0, matching_times[0] - half_interval)
    end_time = matching_times[0] + half_interval
    match_count = 1
    previous_time = matching_times[0]

    # Real frame timestamps are not always perfectly spaced.
    consecutive_limit = sample_interval * 1.5

    for current_time in matching_times[1:]:
        time_difference = current_time - previous_time

        if time_difference <= consecutive_limit:
            end_time = current_time + half_interval
            match_count += 1
        else:
            raw_intervals.append({"start_seconds": start_time, "end_seconds": end_time, "match_count": match_count})

            start_time = max(0, current_time - half_interval)
            end_time = current_time + half_interval
            match_count = 1

        previous_time = current_time

    raw_intervals.append({"start_seconds": start_time, "end_seconds": end_time, "match_count": match_count})

    # First merge: bridge short gaps between positive sample groups.
    merged_intervals = []

    for interval in raw_intervals:
        if not merged_intervals:
            merged_intervals.append(interval.copy())
            continue

        previous_interval = merged_intervals[-1]
        gap = interval["start_seconds"] - previous_interval["end_seconds"]

        if gap <= max_gap_seconds:
            previous_interval["end_seconds"] = interval["end_seconds"]
            previous_interval["match_count"] += interval["match_count"]
        else:
            merged_intervals.append(interval.copy())

    # Apply padding and immediately convert boundaries to milliseconds.
    padded_intervals = []

    for interval in merged_intervals:
        start_seconds = max(0, interval["start_seconds"] - pre_roll_seconds)
        end_seconds = interval["end_seconds"] + post_roll_seconds

        padded_intervals.append(
            {
                "start_ms": round(start_seconds * 1000),
                "end_ms": round(end_seconds * 1000),
                "match_count": interval["match_count"],
            }
        )

    # Final merge is done using integer milliseconds so floating-point
    # precision cannot create fake gaps.
    final_intervals = []

    for interval in padded_intervals:
        if not final_intervals:
            final_intervals.append(interval.copy())
            continue

        previous_interval = final_intervals[-1]

        # Merge overlapping intervals, touching intervals, and a
        # one-millisecond rounding gap.
        if interval["start_ms"] <= previous_interval["end_ms"] + 1:
            previous_interval["end_ms"] = max(previous_interval["end_ms"], interval["end_ms"])
            previous_interval["match_count"] += interval["match_count"]
        else:
            final_intervals.append(interval.copy())

    # Milliseconds are now the canonical boundaries. Seconds are derived
    # from them for display.
    for interval in final_intervals:
        interval["start_seconds"] = interval["start_ms"] / 1000
        interval["end_seconds"] = interval["end_ms"] / 1000

    return final_intervals
