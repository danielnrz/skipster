import json
from pathlib import Path


def load_timeline(file_path):
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"Timeline file does not exist: {file_path}")

    with open(file_path, "r", encoding="utf-8") as json_file:
        data = json.load(json_file)

    intervals = []

    for interval in data.get("intervals", []):
        start_ms = interval.get("start_ms")
        end_ms = interval.get("end_ms")

        if start_ms is None or end_ms is None:
            continue

        intervals.append((int(start_ms), int(end_ms)))

    return intervals
