# Skipster

A desktop media player, built on libVLC, that can analyze a video for one or more
selected people and automatically change the playback speed whenever they are on
screen.

Example:

```
Normal playback:            1.0x
Selected person appears:    2.0x
Selected person leaves:     1.0x
```

The point is not to skip or censor anything. You still see and hear the whole
scene, just faster, for people or scenes you care less about watching at full
speed.

**This project is under active development. It is not finished and not polished
for general use.** Expect rough edges, missing error handling in places, and
features that are still being built out.

## Current state

This is what actually works right now, based on the current code:

- Desktop UI built with PySide6
- Playback through libVLC (`python-vlc`): open a local video file, play, pause,
  stop, seek
- Manual and automatic playback speed control (1x / 1.5x / 2x / 3x)
- Automatic title identification from the filename (season/episode parsing via
  `guessit`), with fallback retries if the filename has extra junk in it
- Automatic cast lookup from TMDB (themoviedb.org): fetches the cast for a movie,
  or the guest stars and main cast for a specific TV episode
- A cast selection screen: clickable cast cards with portrait, name, and
  character, multi-select, with a per-actor speed choice
- Manual reference image selection as a fallback, if you would rather pick your
  own photos than rely on TMDB
- Video analysis pipeline: samples frames from the video (not every single
  frame), detects faces, matches them against reference face embeddings, and
  tracks faces across nearby frames to avoid re-running recognition on every
  sample
- Face detection and recognition via InsightFace (SCRFD for detection, ArcFace
  for recognition), running through ONNX Runtime with GPU support when available
- Face tracking via ByteTrack (the `trackers` package)
- Scene cut detection (PySceneDetect) to reset tracking at hard cuts
- Builds a presence timeline per selected actor, with gap merging so a brief
  cutaway to another character does not bounce the speed back to normal and
  then immediately back up again
- When multiple selected actors are on screen at once, the slowest of their
  chosen speeds wins, so a person you wanted to watch at normal speed is never
  sped up just because someone else in the same shot was set to 3x
- Disk cache for analysis results, keyed by video + reference images + settings,
  so re-opening the same video does not re-run the whole pipeline
- Background analysis with a progress bar and a cancel button
- A custom seek bar that shows colored bands for where each selected actor
  appears in the video, not just a plain progress bar
- Several selectable color themes, and three selectable UI layouts: a
  standard panel layout, a compact "Theater" layout with pill-style
  transport controls, and a "Sidebar" layout with the video on one side and
  all controls in a fixed side panel
- Fullscreen / cinema mode
- Analysis cache eviction: the disk cache is capped at 5 GB by default,
  oldest entries removed first

## Planned features

Not implemented yet:

- Skip and mute playback modes (currently only speed change is supported)
- Custom numeric speed per actor (currently limited to a small preset list)
- A visual timeline editor (you can load a hand-written JSON timeline, but
  there is no UI to edit detected intervals)
- Packaging/distribution (currently run from source only)
- Real testing on Windows and macOS (see Known limitations)

## How it works

```
Reference images (from TMDB portraits, or picked manually)
        |
        v
  Face embeddings
        |
        v
Video --> Frame sampling --> Face detection --> Face matching --> Tracking
                                                                     |
                                                                     v
                                                     Actor presence timeline
                                                                     |
                                                                     v
                                                          Playback rate rules
                                                                     |
                                                                     v
                                                              libVLC playback
```

Video decoding and playback speed changes are handled entirely by libVLC.
Everything else (identification, cast lookup, face recognition, tracking,
timeline building, rate decisions) is separate code that only tells libVLC
what rate to play at.

See `docs/architecture.md` for a more detailed breakdown of each part.

## Installation

Actually tested on Linux (Pop!_OS / Ubuntu-based). Requires Python 3.10 or
newer and libVLC installed as a system package.

```bash
sudo apt install vlc

git clone https://github.com/danielnrz/skipster.git
cd skipster

python3 -m venv .venv
source .venv/bin/activate

pip install -e .
```

If you have an NVIDIA GPU and want hardware-accelerated face detection and
recognition, also install the GPU extra:

```bash
pip install -e ".[gpu]"
```

Without it, InsightFace/ONNX Runtime will still work, just on CPU, which is
noticeably slower during video analysis. There is no NVIDIA/CUDA on Mac, so
the GPU extra is a Linux/Windows-with-NVIDIA-GPU thing only, not for macOS.

### macOS

The code is written to run on macOS (the libVLC video embedding call and
the Wayland/xcb workaround are both already platform-specific, see
`smartplay/player/libvlc_player.py`), but this has only been written and
reasoned through on a Linux machine, not actually run on a Mac. Steps below
are the expected install, not a verified one:

```bash
brew install vlc

git clone https://github.com/danielnrz/skipster.git
cd skipster

python3 -m venv .venv
source .venv/bin/activate

pip install -e .
```

No GPU extra on macOS (no CUDA). InsightFace/ONNX Runtime will run on CPU.
If you try this on a real Mac and something breaks, that is expected to be
possible, not a sign you did something wrong, please open an issue with
what happened.

**Known installation issue:** `insightface` depends on plain `onnxruntime`,
which gets installed alongside `onnxruntime-gpu` and shadows it, silently
forcing CPU-only inference even with the GPU extra installed and a working
GPU. After installing, check and fix this if needed:

```bash
python3 -c "import onnxruntime; print(onnxruntime.get_available_providers())"
```

If `CUDAExecutionProvider` is not in the list, run:

```bash
pip uninstall -y onnxruntime
pip install --force-reinstall --no-deps onnxruntime-gpu==1.26.0
```

Then set up your TMDB credentials for automatic cast lookup:

```bash
cp .env.example .env
```

Edit `.env` and set `TMDB_READ_ACCESS_TOKEN` to your own TMDB API read access
token (free, from themoviedb.org, under Settings > API). Automatic cast lookup
will not work without this, but manual reference image selection still will.

## Running the application

```bash
python3 run.py
```

On Linux, the app forces Qt to use the `xcb` platform plugin automatically
(this is done in `smartplay/app.py`, not something you need to set yourself).
This is because libVLC 3's video embedding expects an X11 window, and most
current desktops run Wayland. This is handled through XWayland and works, but
it is worth knowing about if you see Qt platform warnings in the terminal.

## Basic usage

1. Launch the app and click "Open Video".
2. The app tries to identify the movie or episode from the filename and looks
   up the cast automatically. This takes a few seconds.
3. A cast selection window opens. Click one or more actors, and choose a
   playback speed for each.
4. Click "Analyze Movie". This runs the face detection/recognition pipeline
   over the video and can take a while depending on video length and whether
   a GPU is available. Progress is shown, and it can be cancelled.
5. Once analysis finishes, the seek bar shows colored segments for where each
   actor was detected.
6. Turn on "Auto Mode" and press play. Playback speed changes automatically
   as the selected actors appear and leave.

If automatic identification fails or finds the wrong cast, use "Select
Reference Images (manual)" instead to pick your own photos of the person you
want to track, then click "Analyze Movie".

## Example workflow

```
Video:              episode.mkv
Reference:           TMDB portraits for "Jane Doe" (auto) or your own photos
Normal speed:         1.0x
Selected speed:       2.0x
```

Once analysis finishes, playing the video will run at 1.0x normally and speed
up to 2.0x whenever Jane Doe is on screen, dropping back to 1.0x a few seconds
after she is gone (unless she reappears again quickly, in which case the
speed stays up rather than bouncing back and forth).

## Known limitations

- Analysis takes real time. A full episode can take a couple of minutes even
  with a GPU; slower on CPU only.
- Face recognition can fail on poor reference photos (group shots, extreme
  angles, heavy stylization), or on video frames with motion blur, bad
  lighting, or strong occlusion. Reference images are filtered to reject ones
  where no usable face is found, but this filtering is not perfect.
- TMDB does not track which specific episode a main cast regular actually
  appears in. Guest stars are accurate per episode; main cast members shown
  for a TV episode may not actually be in that particular episode.
- No automated tests cover the GPU/video pipeline, the UI, or the TMDB
  integration, since these need a GPU, real video files, and API access.
  Only the pure logic (timeline building, playback rate rules) has unit
  tests.
- Wayland desktops need XWayland for libVLC's video embedding (handled
  automatically, see above, but still worth knowing about).
- Developed and tested on Linux only. The macOS code path (see Installation)
  has not actually been run on a Mac.
- Batched GPU inference for recognition was tried and reverted: it did
  reduce the number of ONNX Runtime calls, but each call got slower,
  apparently from CUDA having to re-plan for a different batch size (1-3
  faces) almost every call, so it measured slower overall than one
  embedding at a time. See `docs/development.md` for details.

## Roadmap

Current:
- Reliable automatic-reference workflow through TMDB, with manual reference
  images as a fallback
- Multi-actor selection with per-actor speed and conflict resolution
- Actor presence timeline generation with gap smoothing
- Automatic playback speed control

Next:
- Skip and mute playback modes
- Custom numeric speed per actor
- Actually test the macOS install on a real Mac

Later:
- Visual timeline editor
- Packaging for easier installation
- Further analysis speed improvements (batching ONNX calls did not pan
  out, see Known limitations; hardware-accelerated video decode for the
  analysis pass is still untried)

## Project layout

```
smartplay/
    app.py            main window, UI wiring, playback loop
    player/            libVLC wrapper
    identify/           filename/episode identification
    metadata/           TMDB client, cast lookup, background worker
    faces/               face detection/embedding engine, reference validation
    analysis/            video analysis pipeline, actor tracking, scene cuts
    timeline/            turning detections into presence intervals
    rules/               playback rate decision logic
    storage/              analysis result cache
    ui/                   cast selection dialog, seek bar, themes/styling

tests/                 unit tests (timeline building, playback rules)
prototypes/            exploratory scripts from early development, not part
                        of the app, see docs/development.md
docs/                  architecture and development notes
```

## Development

See `docs/development.md` for environment setup, running tests, and notes on
current technical decisions.
