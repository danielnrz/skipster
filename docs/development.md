# Development notes

## Environment setup

See the Installation section in the main `README.md` for the full steps
(system VLC, venv, `pip install -e .`, the `onnxruntime` GPU shadowing fix,
and `.env` setup). This file assumes that is already done.

## Running the app

```bash
python3 run.py
```

Or directly:

```bash
python3 -m smartplay.app
```

## Running tests

```bash
python3 -m pytest tests/ -v
```

Only pure logic is covered right now: `timeline_builder` (interval merging)
and `playback_rule_engine` (rate decisions, slowest-wins conflict
resolution). The video analysis pipeline, UI, and TMDB integration are not
covered by automated tests since they need a GPU, real video files, and a
TMDB API key. When changing those, test manually by actually running the
app against a real video file.

## Useful debugging commands

Check whether the GPU is actually being used (not just available):

```bash
python3 -c "
from smartplay.faces.face_engine import FaceEngine
engine = FaceEngine()
print(engine.detector.models['detection'].session.get_providers())
"
```

If `CUDAExecutionProvider` is not first in that list, see the `onnxruntime`
shadowing fix in the README installation section.

Override the face detection size (default 320, see "Technical decisions"
below):

```bash
SMARTPLAY_FACE_DET_SIZE=512 python3 run.py
```

Limit analysis to a time range while testing, instead of scanning a whole
video:

```bash
SMARTPLAY_ANALYSIS_START=100 SMARTPLAY_ANALYSIS_END=260 python3 run.py
```

Use a separate cache directory (useful when testing cache behavior):

```bash
SMARTPLAY_CACHE_ROOT=/tmp/smartplay_cache python3 run.py
```

## Technical decisions worth knowing about

These were chosen based on actually testing against real video, not
guessed. If you are tuning performance or accuracy, know why these are set
the way they are before changing them.

- **`sample_interval` default is 0.5 seconds**, not the more obvious "every
  frame". Tested 0.25s vs 0.5s vs 1.0s against real footage: 0.5s gives
  detection results nearly identical to 0.25s (same segments, boundaries
  within about 0.1s) for meaningfully less compute. 1.0s loses some real
  detected screen time and is not the default, though it can work if you
  need more speed and accept less precision.

- **ByteTrack's `minimum_consecutive_frames` is set to 1**, not its usual
  higher default. ByteTrack always reports an unconfirmed track (`tracker_id
  = -1`) on a face's first appearance and only confirms it once matched
  again on a later sample. At sparse sampling (0.5s apart), people move
  enough between samples that this second match often does not happen, so a
  face that is only ever sampled once or twice would never get identity
  checked at all. `actor_tracker.py` also explicitly runs identity checks on
  unconfirmed ("PENDING") tracks directly, rather than skipping them, for
  the same reason.

- **`SCENE_CUT_FRAME_STRIDE = 4`** in `video_analyzer.py`: scene cut
  detection only checks every 4th decoded frame, not every one. Tested
  strides of 2/4/6/8/12 against real footage: 4 already matches stride 2
  exactly (same detected segments), higher strides gave only small further
  gains. Scene cut detection still needs to run on most frames (not just
  sampled ones) since a cut can happen between samples and tracking should
  be reset promptly.

- **Face detection size defaults to 320, not InsightFace's more common
  512.** Tested 512 vs 384 vs 320: identical detection results, since
  detection was not actually the bottleneck (ONNX Runtime recognition on
  fixed-size face crops was). Override with `SMARTPLAY_FACE_DET_SIZE` if
  needed for a specific video.

- **Scene cut downscaling uses `cv2.resize`, not
  `av.VideoFrame.reformat()`.** Both can downscale a decoded frame, but
  `reformat()` has real per-call overhead that showed up clearly in
  profiling (about 2.7x slower for this use case). Decode once at full
  resolution via `to_ndarray()`, then downscale with `cv2.resize` for the
  scene cut check only.

- **`thread_type = "AUTO"` is set on the PyAV video stream's codec
  context.** Default decoding is close to single-threaded for most
  consumer H.264 files, since `SLICE` threading (PyAV/ffmpeg's default)
  needs multiple slices per frame, which most encodes do not have. `AUTO`
  lets ffmpeg use frame-level threading instead, roughly 2.7x faster decode
  throughput measured on this project's test file.

- **`ACTOR_GAP_HOLD_SECONDS = 5.0`** in `app.py`: how long an actor can be
  off screen before playback speed drops back to normal. This is a plain
  constant, not exposed in the UI yet.

- **Video embedding is platform-specific in `player/libvlc_player.py`**:
  `set_xwindow()` on Linux, `set_nsobject()` on macOS, `set_hwnd()` on
  Windows. All three exist on the `vlc.MediaPlayer` object from
  `python-vlc`; only the Linux path has actually been run.

## Tried and did not help

Kept here so nobody re-discovers these the hard way. Both were reverted.

- **A position-based cache for unconfirmed ("PENDING") face tracks.** The
  idea: avoid re-running a full identity check on the same physical face
  seen a moment ago, by matching its bounding box to a recent verdict
  instead of ByteTrack's own (stricter) confirmation. Measured hit rate:
  about 1% (3 hits out of 238 lookups). Bounding boxes just move too much
  between 0.5s-apart samples for box-overlap matching to work here, the
  same reason ByteTrack's own confirmation struggles at this sample rate.
  Removed rather than kept for a near-zero win.

- **Batching ArcFace embedding extraction across faces in the same
  frame**, using `get_feat()`'s existing support for a list of crops
  instead of one crop per call. This did reduce the number of ONNX Runtime
  calls (456 embeddings extracted in 277 calls instead of 456). It still
  measured slower overall (about 10s vs about 7s on the same test clip),
  most likely because the batch size changes almost every call (1 face,
  then 3, then 1, ...) and the CUDA execution provider appears to redo
  setup work for each new batch size rather than reusing a cached plan the
  way it can for a fixed size. Might be worth revisiting with a fixed
  batch size (pad with repeated/dummy crops) if analysis speed becomes a
  priority again, but that adds real complexity for an unproven gain, so
  it was not pursued further.

## Known issues to be aware of

- `insightface` pulls in plain `onnxruntime` as a dependency, which shadows
  `onnxruntime-gpu` and silently forces CPU inference. This happens on every
  fresh install, not just this dev machine. See the README installation
  section for the fix.
- `prototypes/` scripts were written during early feasibility testing and
  hardcode a local video file path. They are not part of the app and are
  not run automatically. Useful as reference for how individual pieces
  (libVLC playback, frame sampling, face detection, TMDB lookup) were
  proven out before being built into `smartplay/`, but expect to edit the
  hardcoded paths before running any of them yourself.
