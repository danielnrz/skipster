from smartplay.faces.reference_validator import filter_usable_references
from smartplay.identify.filename_identifier import identify_from_filename
from smartplay.metadata.tmdb_client import TMDBClient

MAX_MAIN_CAST = 8
MAX_PORTRAITS_PER_ACTOR = 3


class IdentificationError(Exception):
    pass


def identify_and_fetch_cast(video_path, tmdb_client=None, face_engine=None, log_callback=None):
    """Full Phase 2 pipeline: filename -> TMDB title match -> cast + portraits.

    Returns {media_type, title, tmdb_id, season, episode, cast: [...]}.
    Each cast entry: {person_id, name, character, confirmed, portrait_paths}.
    `confirmed` means TMDB attributes this specific episode to the actor
    (guest star credit, or any movie cast credit) -- not just "is a
    regular on this show", since TMDB doesn't track per-episode presence
    for the main line-up.
    """

    def log(message):
        if log_callback:
            log_callback(message)

    guess = identify_from_filename(video_path)

    if not guess["title_candidates"]:
        raise IdentificationError(f"Could not extract a title from filename: {video_path}")

    client = tmdb_client or TMDBClient()

    if guess["media_type"] == "episode":
        if guess["season"] is None or guess["episode"] is None:
            raise IdentificationError("Filename looks like an episode but no season/episode number was found.")

        series = match_title(client.search_tv, guess["title_candidates"], log)

        if series is None:
            raise IdentificationError(f"No TMDB TV match found for: {guess['title']}")

        cast = build_tv_cast(client, series["id"], guess["season"], guess["episode"])

        result = {
            "media_type": "episode",
            "title": series.get("name", guess["title"]),
            "tmdb_id": series["id"],
            "season": guess["season"],
            "episode": guess["episode"],
            "cast": cast,
        }
    else:
        movie = match_title(client.search_movie, guess["title_candidates"], log, year=guess["year"])

        if movie is None:
            raise IdentificationError(f"No TMDB movie match found for: {guess['title']}")

        cast = build_movie_cast(client, movie["id"])

        result = {
            "media_type": "movie",
            "title": movie.get("title", guess["title"]),
            "tmdb_id": movie["id"],
            "season": None,
            "episode": None,
            "cast": cast,
        }

    log(f"Matched: {result['title']} ({result['media_type']})")
    log(f"Cast candidates: {len(result['cast'])}")

    attach_portraits(client, result["cast"], face_engine, log)

    result["cast"] = [member for member in result["cast"] if member["portrait_paths"]]

    log(f"Cast with usable portraits: {len(result['cast'])}")

    return result


def match_title(search_fn, title_candidates, log, **extra_kwargs):
    for candidate in title_candidates:
        log(f"Searching TMDB for: {candidate!r}")
        results = search_fn(candidate, **extra_kwargs) if extra_kwargs else search_fn(candidate)

        if results:
            return results[0]

    return None


def build_tv_cast(client, series_id, season, episode):
    episode_credits = client.get_tv_episode_credits(series_id, season, episode) or {}
    aggregate_credits = client.get_tv_aggregate_credits(series_id) or {}

    cast_by_id = {}

    guest_stars = episode_credits.get("guest_stars") or episode_credits.get("cast") or []

    for person in guest_stars:
        cast_by_id[person["id"]] = {
            "person_id": person["id"],
            "name": person["name"],
            "character": person.get("character", ""),
            "confirmed": True,
            "profile_path": person.get("profile_path"),
            "portrait_paths": [],
        }

    main_cast = sorted(aggregate_credits.get("cast", []), key=lambda person: person.get("order", 999))

    for person in main_cast[:MAX_MAIN_CAST]:
        if person["id"] in cast_by_id:
            continue

        roles = person.get("roles") or []
        character = roles[0]["character"] if roles else ""

        cast_by_id[person["id"]] = {
            "person_id": person["id"],
            "name": person["name"],
            "character": character,
            "confirmed": False,
            "profile_path": person.get("profile_path"),
            "portrait_paths": [],
        }

    return list(cast_by_id.values())


def build_movie_cast(client, movie_id):
    credits = client.get_movie_credits(movie_id) or {}
    cast = sorted(credits.get("cast", []), key=lambda person: person.get("order", 999))

    return [
        {
            "person_id": person["id"],
            "name": person["name"],
            "character": person.get("character", ""),
            "confirmed": True,
            "profile_path": person.get("profile_path"),
            "portrait_paths": [],
        }
        for person in cast[:MAX_MAIN_CAST * 2]
    ]


def attach_portraits(client, cast, face_engine, log):
    if face_engine is None:
        from smartplay.faces.face_engine import FaceEngine

        face_engine = FaceEngine()

    for member in cast:
        candidate_paths = collect_candidate_image_paths(client, member)

        if not candidate_paths:
            continue

        local_paths = []

        for image_path in candidate_paths:
            try:
                local_paths.append(client.download_image(image_path))
            except Exception as error:
                log(f"Could not download portrait for {member['name']}: {error}")

        usable, rejected = filter_usable_references(local_paths, face_engine)

        for path, reason in rejected:
            log(f"Rejected reference image for {member['name']} ({reason}): {path}")

        member["portrait_paths"] = usable


def collect_candidate_image_paths(client, member):
    paths = []

    if member.get("profile_path"):
        paths.append(member["profile_path"])

    try:
        profiles = client.get_person_images(member["person_id"])
    except Exception:
        profiles = []

    profiles = sorted(profiles, key=lambda profile: profile.get("vote_count", 0), reverse=True)

    for profile in profiles:
        file_path = profile.get("file_path")

        if file_path and file_path not in paths:
            paths.append(file_path)

        if len(paths) >= MAX_PORTRAITS_PER_ACTOR:
            break

    return paths[:MAX_PORTRAITS_PER_ACTOR]
