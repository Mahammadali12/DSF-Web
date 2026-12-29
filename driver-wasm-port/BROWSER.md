# Local browser renderer

Run from the installation root on an x86 Linux host with i386 support.
The supplied game and `native-port/peloader` run locally. A Chrome worker
receives D3D9 commands and renders a 960×540 OffscreenCanvas with WebGL2.
There is no remote rendering service. The tab needs the local launcher.

## Build and play

Install the native build dependencies described in
[README-PELOADER](../native-port/README-PELOADER.md), Python 3.10+ with
aiohttp, Emscripten and Chrome with hardware WebGL2, S3TC and float color
buffers. The build scripts also detect the SDK already in this installation.

```sh
./native-port/build_peloader.sh
./driver-wasm-port/renderer/build.sh
DSF_WS_PORT=8765 python3 native-port/play.py
```

Open the printed loopback URL, including its temporary fragment, in a single
tab. Press Enter to select and use the arrow keys to drive. Shift switches
views where allowed. WASD moves the aerial camera. Use Escape for pause,
Space for the handbrake and double-click for fullscreen. Click Enable sound
if the browser blocks playback. Close the tab to end the session.

Keep the same browser profile and port to resume a browser save. Each
launch stages a private copy of the local offline profile. If the browser
has a 19,704-byte autosave, it takes priority. The native file shim still
validates and atomically replaces the private staging file. CloseHandle
waits for a separate checkpoint channel to confirm the IndexedDB transaction
and byte-for-byte readback. IndexedDB keeps the previous and current
versions together. Closing the tab mid-save may discard an uncommitted update.
DSF_CHROME=1 is a headless test mode with a disposable browser profile.
No browser save is written back to the installation. Other settings and
replays in the temporary directory expire with the session.

Omitting DSF_WS_PORT keeps the SDL launcher. The WebSocket server binds to
127.0.0.1 and accepts one tab with the launch token and matching origin.
Keep that URL private. The loader sees a socket pair, with DGL2 selecting
length-delimited chunks and a bounded geometry dictionary. The browser is
the WebSocket client. It sends a complete DirectInput keyboard and mouse
snapshot for every submitted frame. Two initial input credits allow the
simulation and renderer to run concurrently.

## Sound and movies

Wwise uses a separate WebSocket connected to the page, so shader work
cannot block the worklet's PCM feed. The launcher logs the peak, queue
depth and cumulative underruns for every ten seconds of audio.
Use DSF_MUTE=1 to mute both audio sources, DSF_SKIP_LOGOS=1 to skip embedded
clips, or DSF_SKIP_MOVIES=1 for benchmarks. Build the optional browser Bink
module from the FFmpeg 7.1.1 source archive with

```sh
mkdir -p .bench/live
curl -fL https://ffmpeg.org/releases/ffmpeg-7.1.1.tar.xz -o .bench/live/ffmpeg-7.1.1.tar.xz
./driver-wasm-port/renderer/build-movies.sh
node driver-wasm-port/tools/test-movies.mjs
python3 driver-wasm-port/tools/test-storage.py
python3 driver-wasm-port/tools/test-input.py
```

The build verifies the archive hash and compiles only the Bink demuxer,
decoders and required libraries. The test needs the native ffmpeg executable.
The movie worker sends Y, Cr, Cb and optional alpha back to the game's
texture locks so overlays, timing and movie completion stay under game
control. Selected audio tracks are mixed at 48 kHz. If the optional Wasm
module isn't built, install native FFmpeg for the launcher's fallback.
Generated libraries, captures and game data remain local.

## Capture and replay

Use fresh output names. The measurement build archives the checked-in
native source and adds per-frame timing. Pillow and NumPy are needed to
inspect the screenshots and compare images. These commands run the
included input sequence on a private profile. Check the speed HUD and
vehicle motion before accepting a capture.

```sh
python3 driver-wasm-port/tools/record-frames.py --native baseline1
python3 driver-wasm-port/tools/native-baseline.py .bench/baseline1
python3 driver-wasm-port/tools/record-frames.py trace1
python3 measure/replay/bench.py trace1 replay1 51 300 live
python3 measure/replay/check.py trace1 replay1
DSF_TRACE=1 python3 measure/replay/bench.py trace1 profile1 51 300 live
python3 driver-wasm-port/tools/trace-report.py .bench/profile1/chrome.json
```

## Sustained driving measurement

The Free Drive test uses a specific local script hash. It selects the game's
Free Drive progression in a private test copy. The installed file and normal
launcher are unchanged. This is an explicit benchmark fixture because the
installed save otherwise opens a mandatory tutorial with camera interruptions.
The test starts a temporary Chrome profile, navigates Story, detects the
Shift selection and speed bars, presses the accelerator and records worker
timestamps after each WebGL submission. Display refresh and physical
scanout are outside this measurement.

```sh
ulimit -c 0
export __NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia
mkdir -p .bench
DSF_RUN=trial1 DSF_MUTE= DSF_CAPTURE_EVERY=150 python3 driver-wasm-port/tools/free-drive.py >.bench/trial1.log 2>&1
python3 driver-wasm-port/tools/drive-report.py .bench/trial1
python3 driver-wasm-port/tools/audio-report.py .bench/trial1.log
python3 driver-wasm-port/tools/thread-report.py .bench/trial1
```

The PRIME variables are specific to this dual-GPU laptop. Check the device
line in the launch output. Repeat in new directories, one run at a time.
The report uses nearest-rank p95 over all consecutive intervals from
DSF_BEGIN through the first submission after DSF_DURATION seconds. Defaults
are 3800 and 300. Each run needs 9,000 or more frames, p95 at most 33.3 ms,
and screenshots showing sustained driving. Inspect these separately from
the timing check. A high draw count alone also occurs in the Shift selector.
In this benchmark only, a helper monitors the minimap and speedometer,
eases off the accelerator in traffic, backs away after collisions, and
selects another car after a wreck. It presses Enter on a frozen map
without the speed HUD to clear the police tutorial. Short stops
and transitions count toward the measured time. The report screens for
contrast in the MPH field and repeated low-motion samples. Check the PNGs
as well. The empty mute variable enables sound for these trials.
`frames.tsv` includes CPU submission duration, draw count and wire bytes.
`threads.jsonl` stores per-thread user plus system clock ticks every 300
frames. When running a scripted trial, an empty file named `stop` in its
output directory ends it early. A file named `keys` replaces the current
script with relative frame, key, duration triples.
