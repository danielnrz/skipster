"""
Phase 0, step 5: end-to-end sanity check.
TMDB cast lookup -> download a real actor portrait -> embed it -> scan the
actual episode for that face -> report timestamps + similarity.

This also switches frame reading to sequential grab() (skipping via .read()
in a loop) instead of cap.set(CAP_PROP_POS_FRAMES) seeks, since prototype 02
showed seek-based sampling costs ~1s/frame on this file (keyframe-seek
overhead), not a GPU bottleneck.

Run: python3 prototypes/03_tmdb_match.py /path/to/S09E24.mkv
"""

import os
import sys
import time

import cv2
import numpy as np
import requests
from dotenv import load_dotenv
from insightface.app import FaceAnalysis

load_dotenv()

TMDB_TOKEN = os.environ["TMDB_READ_ACCESS_TOKEN"]
TMDB_BASE = "https://api.themoviedb.org/3"
HEADERS = {"Authorization": f"Bearer {TMDB_TOKEN}", "accept": "application/json"}

SERIES_NAME = "Grey's Anatomy"
SEASON = 9
EPISODE = 24


def tmdb_get(path, **params):
    r = requests.get(f"{TMDB_BASE}{path}", headers=HEADERS, params=params, timeout=15)
    r.raise_for_status()
    return r.json()


def find_series():
    res = tmdb_get("/search/tv", query=SERIES_NAME)
    top = res["results"][0]
    print(f"matched series: {top['name']} (id={top['id']})")
    return top["id"]


def pick_reference_actor(series_id):
    ep_credits = tmdb_get(f"/tv/{series_id}/season/{SEASON}/episode/{EPISODE}/credits")
    agg = tmdb_get(f"/tv/{series_id}/aggregate_credits")

    # Meredith Grey (Ellen Pompeo) is the one character guaranteed to be a
    # main-cast regular across the whole series -- good ground truth target.
    for person in agg["cast"]:
        if "Meredith Grey" in [r["character"] for r in person.get("roles", [])]:
            return person

    # fallback: first episode guest star with a profile photo
    for person in ep_credits.get("guest_stars", []):
        if person.get("profile_path"):
            return person

    raise RuntimeError("no usable cast member with a profile photo found")


def download_profile_image(profile_path, out_path):
    url = f"https://image.tmdb.org/t/p/h632{profile_path}"
    r = requests.get(url, timeout=15)
    r.raise_for_status()
    with open(out_path, "wb") as f:
        f.write(r.content)
    return out_path


def cosine_sim(a, b):
    return float(np.dot(a, b))


def main():
    if len(sys.argv) < 2:
        print("usage: python3 03_tmdb_match.py /path/to/video.mkv")
        sys.exit(1)
    video_path = sys.argv[1]

    series_id = find_series()
    actor = pick_reference_actor(series_id)
    name = actor["name"]
    character = actor["roles"][0]["character"] if actor.get("roles") else actor.get("character", "?")
    print(f"reference actor: {name} as {character} (tmdb person_id={actor['id']})")

    ref_img_path = f"/tmp/ref_{actor['id']}.jpg"
    download_profile_image(actor["profile_path"], ref_img_path)
    print(f"downloaded reference portrait -> {ref_img_path}")

    print("loading buffalo_l...")
    app = FaceAnalysis(name="buffalo_l", providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
    app.prepare(ctx_id=0, det_size=(640, 640))

    ref_frame = cv2.imread(ref_img_path)
    ref_faces = app.get(ref_frame)
    if not ref_faces:
        raise RuntimeError("no face detected in reference portrait -- would need rejection/retry in real pipeline")
    ref_embedding = max(ref_faces, key=lambda f: f.det_score).normed_embedding
    print(f"reference embedding ready (det_score={ref_faces[0].det_score:.3f})")

    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    step_frames = max(1, round(fps * 1.0))  # ~1 sample/sec via sequential grab, no seeking

    scan_seconds = 480  # first 8 minutes, enough to hit several scenes
    max_frames_to_scan = int(scan_seconds * fps)

    matches = []
    frame_idx = 0
    t0 = time.time()
    sampled = 0

    while frame_idx < max_frames_to_scan:
        ok, frame = cap.read()
        if not ok:
            break
        if frame_idx % step_frames == 0:
            sampled += 1
            faces = app.get(frame)
            for f in faces:
                sim = cosine_sim(ref_embedding, f.normed_embedding)
                if sim > 0.35:  # loose net for the smoke test; real thresholding is a later phase
                    t_s = frame_idx / fps
                    matches.append((t_s, sim))
                    print(f"[t={t_s:6.1f}s] similarity={sim:.3f}")
        frame_idx += 1
    cap.release()

    elapsed = time.time() - t0
    print(
        f"\nscanned {sampled} sampled frames over {scan_seconds}s of video in {elapsed:.1f}s "
        f"({sampled/elapsed:.2f} frames/s) via sequential decode"
    )
    if matches:
        best = max(matches, key=lambda m: m[1])
        print(f"best match: t={best[0]:.1f}s similarity={best[1]:.3f}")
    else:
        print("no matches above threshold in scanned range")


if __name__ == "__main__":
    main()
