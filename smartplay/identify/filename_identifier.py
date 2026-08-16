from pathlib import Path

import guessit


def identify_from_filename(video_path):
    """Parse a local video filename into a best-effort media guess.

    Returns a dict: {media_type: "episode"|"movie", title, season, episode, year}
    guessit folds junk prefixes (release-group tags, "Tset_Vid_" style test
    markers, etc.) into the title -- title_candidates offers progressively
    trimmed versions of the title so callers can retry a metadata search
    against each one until a match is found.
    """
    filename = Path(video_path).name
    info = guessit.guessit(filename)

    title = str(info.get("title", "")).strip()
    media_type = "episode" if info.get("type") == "episode" else "movie"

    season = info.get("season")
    episode = info.get("episode")
    year = info.get("year")

    return {
        "media_type": media_type,
        "title": title,
        "season": int(season) if season is not None else None,
        "episode": int(episode) if episode is not None else None,
        "year": int(year) if year is not None else None,
        "title_candidates": build_title_candidates(title),
    }


def build_title_candidates(title):
    """Progressively drop leading words from the title.

    Guards against junk prefixes that guessit couldn't separate from the
    real title (e.g. a manually renamed test file). Cheap because each
    candidate is only tried against the metadata API if the previous one
    returned no results.
    """
    words = title.split()

    if not words:
        return [title] if title else []

    candidates = []

    for drop in range(len(words)):
        candidate = " ".join(words[drop:]).strip()

        if candidate and candidate not in candidates:
            candidates.append(candidate)

    return candidates
