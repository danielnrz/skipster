# Architecture

This document describes how the pieces fit together. For what currently
works vs what is still missing, see the main `README.md`.

## Layers

```
smartplay/
    app.py       main window: builds the UI, wires buttons to logic, runs
                  the playback timer loop
    player/       thin wrapper around python-vlc
    identify/     guesses a title/season/episode from the filename
    metadata/     talks to TMDB, builds the cast list, downloads portraits
    faces/        face detection/embedding (InsightFace), reference image
                   validation
    analysis/      the actual video scan: decode, sample, detect, track,
                   recognize, build scene cuts
    timeline/      turns raw per-sample detections into merged time
                   intervals per actor
    rules/         decides the playback rate for a given timestamp
    storage/       disk cache for analysis results
    ui/            cast selection dialog, custom seek bar, color themes
```

Nothing outside `analysis/` and `faces/` touches InsightFace or ONNX Runtime
directly. Nothing outside `player/` touches python-vlc directly. This keeps
the GPU/video-decoding parts separate from the UI and from each other.

## Playback

`smartplay/player/libvlc_player.py` wraps a `vlc.Instance()` and a single
`MediaPlayer`. The video renders into a plain `QFrame` using its native
window ID, through a different libVLC call per platform (`set_xwindow` on
Linux, `set_nsobject` on macOS, `set_hwnd` on Windows). `MainWindow` runs a
`QTimer` every 200ms that reads the current playback position from libVLC
and, if auto mode is on, asks the rule engine what rate should apply right
now, and calls `vlc_player.set_rate()` if it needs to change.

libVLC handles decoding, audio, subtitles, seeking, and rate changes. None of
that is reimplemented here.

## Identifying the video and finding the cast

`smartplay/identify/filename_identifier.py` uses `guessit` to pull a title,
season, and episode number out of the filename. Since filenames are often
messy (release tags, random prefixes), it also builds a list of
progressively trimmed title candidates (dropping leading words) to retry
against TMDB if the first search comes back empty.

`smartplay/metadata/cast_service.py` takes that guess and:

1. Searches TMDB for a matching TV show or movie.
2. For a TV episode, fetches the episode's guest stars (TMDB tracks this
   accurately per episode) and the show's main cast (TMDB does not track
   which episodes a regular actually appears in, so these are shown but not
   guaranteed to be in that specific episode).
3. Downloads a few candidate portrait photos per actor.
4. Runs each candidate photo through face detection and keeps only the ones
   where a single confident face was found, rejecting group shots, no-face
   images, or low-confidence detections.

The result is a list of actors, each with 1-3 validated reference photos,
shown in `smartplay/ui/cast_dialog.py` for the user to pick from.

## Video analysis

`smartplay/analysis/video_analyzer.py` is the main scan loop. For a chosen
video and a list of reference actors, it:

1. Opens the video with PyAV and decodes frames sequentially (not through
   libVLC; this is a completely separate decode pass, so it cannot interfere
   with playback).
2. Feeds a downscaled copy of most decoded frames to a scene cut detector
   (PySceneDetect). Only every 4th frame is checked (`SCENE_CUT_FRAME_STRIDE`
   in `video_analyzer.py`), which is enough to catch cuts without the cost of
   checking every single frame.
3. On a scene cut, resets face tracking, since a tracked face's identity
   should not be trusted across a hard cut.
4. At a fixed sample interval (default 0.5 seconds, not every frame), runs
   face detection on the full-resolution frame and updates tracking.

`smartplay/analysis/actor_tracker.py` does the per-sample work:

- Detects faces (SCRFD, via `smartplay/faces/face_engine.py`).
- Feeds detections into a ByteTrack tracker to link faces across nearby
  samples, so recognition does not need to run on literally every sample for
  the same face.
- When a face needs checking (new, or a track that has gone a while without
  a positive match), computes its embedding and compares it against every
  reference actor's embeddings. If a similarity is above the identity
  threshold, that track is marked as matching that actor.

The output is a list of samples, each recording which actors (if any) were
present at that timestamp.

## Timeline and playback rules

`smartplay/timeline/timeline_builder.py` takes the raw samples for one actor
and turns them into merged time intervals:

- Groups nearby positive samples together.
- Bridges gaps up to `ACTOR_GAP_HOLD_SECONDS` (5 seconds, in `app.py`) so a
  brief cut to another character does not drop the speed back to normal and
  then immediately speed back up a moment later.
- Pads the start and end of each interval slightly (pre-roll/post-roll) so
  the speed change does not feel like it clips the actor's entrance/exit.

`smartplay/rules/playback_rule_engine.py` holds one set of intervals and a
chosen speed per selected actor. Given a timestamp, it returns the slowest
speed among all actors currently present, or normal speed if nobody selected
is on screen. "Slowest wins" so that picking one actor for normal speed
never gets overridden by another actor in the same shot who was set faster.

## Caching

`smartplay/storage/analysis_cache.py` stores analysis results under
`~/.cache/smartplay/analysis/<hash>/`, where the hash is built from a
fingerprint of the video file, the reference images used, and all the
analysis settings (sample interval, thresholds, etc). If a matching cache
entry exists, analysis is skipped entirely and the cached result is loaded
instead. Changing any of those inputs produces a different hash, so stale
results are never silently reused. The cache is capped at 5 GB by default
(`AnalysisCache(max_cache_bytes=...)`); once over budget, the oldest
entries (by when they were written, not last read) are deleted first.

TMDB responses and downloaded portrait images are cached separately under
`~/.cache/smartplay/metadata/` and `~/.cache/smartplay/portraits/`, with no
eviction on those yet since they are much smaller (JSON responses and
small portrait images, not full analysis results).
