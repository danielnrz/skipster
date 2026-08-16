"""
Test the new Phase 2 layers end-to-end (no GUI): filename -> TMDB match ->
cast + validated portrait reference images, against the real test file.

Run: python3 prototypes/05_identify_and_cast_test.py
"""

import sys

sys.path.insert(0, ".")

from dotenv import load_dotenv

load_dotenv()

from smartplay.identify.filename_identifier import identify_from_filename
from smartplay.metadata.cast_service import identify_and_fetch_cast

VIDEO_PATH = "/home/daniel/Downloads/Tset_Vid_Greys.Anatomy.S09E24.mkv"


def main():
    guess = identify_from_filename(VIDEO_PATH)
    print("guessit result:", guess)

    result = identify_and_fetch_cast(VIDEO_PATH, log_callback=print)

    print(f"\nMatched: {result['title']} (tmdb_id={result['tmdb_id']}, S{result['season']}E{result['episode']})")
    print(f"Cast with usable portraits: {len(result['cast'])}\n")

    for member in result["cast"]:
        confirmed = "guest/confirmed" if member["confirmed"] else "main cast"
        print(f"  {member['name']} as {member['character']!r} [{confirmed}] -> {len(member['portrait_paths'])} portrait(s)")
        for path in member["portrait_paths"]:
            print(f"      {path}")


if __name__ == "__main__":
    main()
