# Driver San Francisco browser port

## Scope and gate state

Stage 0 was accepted by the user. The earlier measurements labelled high draw counts as driving. A new pilot showed the Shift selector over the street at those counts. The old figures are historical only. Use the HUD-verified windows below. Keep game data, profiles, generated code and traces local under the ignored `.bench/`. Keep the WAT translator and JS runtime unchanged.

The target is entirely client-side driving for five minutes at 960×540, p95 frame time ≤33.3 ms in three fresh runs. Stopped at the Stage 1 gate. Both backends exceeded the CPU limit. See [all local evidence](.bench/evidence.html). Replay at least 300 consecutive driving frames with buffer and texture uploads in a browser worker. Compare the image and require CPU p95 ≤15 ms and GPU p95 ≤25 ms. If over budget try WebGPU with sm3.mjs, report both, then wait. Stage 2 is on hold. Its replacement gate uses measured real main-thread work in ms multiplied by Wasm time divided by original machine-code time on identical inputs, with a limit of 25 ms.

## 0b.1 | Fresh driving runs

The build uses the checked-in native source in a separate directory, with serial translation units, a new session and a memory limit. The copied launcher uses a private offline profile. The runs skip movies, mute audio, hide the window, select the Alfa with Left Shift and hold Up. See each run.log for the complete input script. Frame times are taken before swap. Each perf line covers a whole block. The summary uses elapsed ticks over the specified range, with the start excluded, and nearest-rank p95. Screenshot readbacks inside the window count toward elapsed time.

```sh
mkdir -p .bench
setsid --fork --wait prlimit --as=3221225472 bash measure/build.sh >.bench/build.log 2>&1
ulimit -c 0
for name in drive1 drive2 drive3; do python3 measure/run.py "$name" || exit; done
grep -hE '^\[(gl|perf)\]' .bench/drive{1,2,3}/run.log >.bench/driving-perf.log
python3 measure/report.py drive1 drive2 drive3
```

Raw summary follows. Full logs (including startup, menus and loading) are in [.bench/driving-perf.log](.bench/driving-perf.log) in run order. Each directory contains run.log and frames.tsv. The three [first](.bench/drive1/drive.png), [second](.bench/drive2/drive.png) and [third](.bench/drive3/drive.png) screenshots are lossless conversions of shot-2750.ppm. The surrounding shot-2650 through shot-2800 sequence shows the car accelerating and moving relative to the crosswalk, with the speed HUD present. The subsequent tutorial camera move is excluded. The strict 10% repeatability expectation was missed. Keep all runs. This short window does not establish sustained performance.

```text
[gl] Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2)
drive1 (2650,2800] frames=150 fps=63.310 ms/frame=15.795 p95=21.682 draws/frame=1390.41
drive2 (2650,2800] frames=150 fps=57.997 ms/frame=17.242 p95=22.051 draws/frame=1426.92
drive3 (2650,2800] frames=150 fps=54.118 ms/frame=18.478 p95=24.223 draws/frame=1412.37
FPS spread (max/min - 1) = 16.984%
```

## 0b.2 | CPU per thread

The initial [cpu run](.bench/cpu/run.log) uses the normal loader. The [waits run](.bench/waits/run.log) adds leader-only thread CPU clocks around Sleep, SwitchToThread, single/multiple object waits and contended critical sections. The renderer synchronizes the parent at each boundary. Use these runs for CPU only. The setup pause affects wall FPS. Each row below is a task's Linux schedstat runtime delta over the same frame IDs as above. Thread clocks include instrumentation. Present runs on a different game thread from the process leader.

```sh
dnf --repo=fedora --repo=updates download --destdir=.bench perf
(cd .bench && rpm -K perf*.rpm && rpm2cpio perf*.rpm | cpio -id ./usr/bin/perf)
PROFILE=1 python3 measure/run.py cpu
WAITS=1 setsid --fork --wait prlimit --as=3221225472 bash measure/build.sh
PROFILE=1 python3 measure/run.py waits
python3 measure/split.py waits
head .bench/waits/addresses
pc=$(awk '/^\[wait\] Sleep/{print $3}' .bench/waits/run.log)
objdump -d -Mintel --start-address=$((pc-48)) --stop-address=$((pc+64)) Driver.exe
```

Perf recorded user CPU on the leader and finalized on SIGINT. No Driver.exe symbols were available. See [IP counts](.bench/waits/addresses), [samples](.bench/waits/samples), [maps](.bench/waits/maps), [raw scheduler readings](.bench/waits/schedstat.json). Disassembly around the measured Sleep return shows a retry loop comparing atomic counters. Sleep time here is CPU inside the shim, excluding descheduled wall time. Pure guest spins and limiter work outside the measured calls cannot be reliably separated from useful work by these samples. Do not use the remainder for the Stage 2 projection.

```text
['/home/maqa/Driver - San Francisco/.bench/usr/bin/perf', 'record', '-t', '19334', '-e', 'cpu-clock:u', '-F', '997', '-o', 'perf.data']
[wait] Present tid=19342 leader=19334
[ perf record: Captured and wrote 0.063 MB perf.data (440 samples) ]
game 19334 peloader 445186184 ns 2.967908 ms/frame
game 19336 peloader 411154057 ns 2.741027 ms/frame
game 19337 peloader 311412616 ns 2.076084 ms/frame
game 19338 peloader 317012632 ns 2.113418 ms/frame
game 19339 peloader 47943429 ns 0.319623 ms/frame
game 19340 peloader 39951911 ns 0.266346 ms/frame
game 19341 peloader 40555919 ns 0.270373 ms/frame
game 19342 peloader 811088174 ns 5.407254 ms/frame
game 19343 peloader 0 ns 0.000000 ms/frame
game 19344 peloader 0 ns 0.000000 ms/frame
game 19345 peloader 10509076 ns 0.070061 ms/frame
game 19358 peloader 0 ns 0.000000 ms/frame
game 19359 peloader 90333533 ns 0.602224 ms/frame
game 19365 peloader 0 ns 0.000000 ms/frame
game 19502 peloader 17881128 ns 0.119208 ms/frame
renderer 19333 renderer 1964882510 ns 13.099217 ms/frame
renderer 19347 pool-spawner 0 ns 0.000000 ms/frame
renderer 19348 gmain 0 ns 0.000000 ms/frame
renderer 19350 gdbus 0 ns 0.000000 ms/frame
renderer 19351 dconf worker 0 ns 0.000000 ms/frame
renderer 19352 wl_cursor_surfa 0 ns 0.000000 ms/frame
renderer 19353 rendere:disk$0 0 ns 0.000000 ms/frame
renderer 19354 renderer:sh0 0 ns 0.000000 ms/frame
renderer 19355 render:traceq0 0 ns 0.000000 ms/frame
renderer 19356 renderer:gdrv0 621381387 ns 4.142543 ms/frame
renderer 19357 [pango] fontcon 0 ns 0.000000 ms/frame
single 0x00c5f231 13 calls 19606 ns 0.000131 ms/frame
single 0x008f110f 21 calls 37488 ns 0.000250 ms/frame
Sleep 0x00bc8bb9 272 calls 3381460 ns 0.022543 ms/frame
single 0x00baae40 150 calls 180948 ns 0.001206 ms/frame
single 0x00bad7f6 150 calls 2810127 ns 0.018734 ms/frame
leader 19334 total 2.967908 measured wait APIs 0.042864 unclassified 2.925044 ms/frame
6            bdd0d4 [unknown] (/tmp/perf-19334.map)
5            bb5c0e [unknown] (/tmp/perf-19334.map)
4            bb60c7 [unknown] (/tmp/perf-19334.map)
4            baee24 [unknown] (/tmp/perf-19334.map)
4            ab6079 [unknown] (/tmp/perf-19334.map)
4            5f03e3 [unknown] (/tmp/perf-19334.map)
4            5a0d0a [unknown] (/tmp/perf-19334.map)
3            408611 [unknown] (/tmp/perf-19334.map)
3            6bb5be [unknown] (/tmp/perf-19334.map)
3            5ecc29 [unknown] (/tmp/perf-19334.map)
```

## 0b.3 | VSync

The baseline already had SDL swap interval zero until the last replay event. The comparison also sets Mesa vblank_mode=0 and VSync=0 in the private graphics.ini. The VSync-off test exceeded the baseline, though the spread limits attribution. There is no exposed separate frame cap setting in that file. No internal limiter patch was attempted. The [offcpu profile](.bench/offcpu/run.log) is separate from the [off run](.bench/off/run.log) used for FPS.

```sh
NO_VSYNC=1 PROFILE=1 python3 measure/run.py offcpu  # WAITS build
setsid --fork --wait prlimit --as=3221225472 bash measure/build.sh
NO_VSYNC=1 python3 measure/run.py off
grep -E 'VSync' .bench/off/Ubisoft/*/graphics.ini
grep 'end=27' .bench/off/run.log
python3 measure/report.py off
python3 measure/split.py offcpu
```

```text
VSync = 0
PreciseVSync = 0
[perf] end=2701 frames=60 fps=72.579 ms/frame=13.778 draws/frame=1450.27 interval=0
[perf] end=2761 frames=60 fps=76.020 ms/frame=13.154 draws/frame=1386.97 interval=0
off (2650,2800] frames=150 fps=74.395 ms/frame=13.442 p95=16.608 draws/frame=1421.21
Sleep 0x00bc8bb9 280 calls 3682516 ns 0.024550 ms/frame
single 0x00baae40 150 calls 166854 ns 0.001112 ms/frame
single 0x00bad7f6 150 calls 2855387 ns 0.019036 ms/frame
single 0x008f110f 21 calls 38013 ns 0.000253 ms/frame
single 0x00c5f231 9 calls 14739 ns 0.000098 ms/frame
leader 19625 total 3.012350 measured wait APIs 0.045050 unclassified 2.967300 ms/frame
```

## 0b.4 | Evidence and commit boundary

The [unstaged lift.py diff](.bench/lift.diff) is preserved verbatim. The existing renderer.cpp edit also stays unstaged. Only measurement sources and this report belong in the measurement commits. Run the verification from the original checkout with its local evidence present.

```sh
git diff -- driver-wasm-port/tools/lift.py
python3 measure/verify.py
```

```text
drive1 2910 frames 48 perf lines
drive2 2910 frames 48 perf lines
drive3 2910 frames 48 perf lines
cpu 2910 frames 48 perf lines
verified 26 thread deltas
waits 2910 frames 48 perf lines
verified 26 thread deltas
off 2910 frames 48 perf lines
offcpu 2910 frames 48 perf lines
verified 26 thread deltas
Full log and unstaged lift.py diff verified
```

## Stage 1 | Recorded driving and WebGL2

The capture build archives the checked-in native renderer, scales full-size color and depth targets, viewports and blits to the drawable, and leaves source textures and auxiliary targets intact. The truck accelerates past traffic and the sidewalk. Check [start](.bench/capture/shot-5100.ppm), [middle](.bench/capture/shot-5250.ppm) and [end](.bench/capture/shot-5400.ppm). The [native log](.bench/capture/run.log) gives each frame's ID, draw packets, texture uploads, uncompressed payload bytes, file size and dictionary size. The local trace starts with resource/state history without earlier draws and clears. A warmup precedes timing. Repeated geometry uses exact byte equality and is expanded and uploaded again on replay.

The browser runs the archived renderer.cpp and sm3.hpp adapted to GLSL ES via web.py and compiled with Emscripten. A producer worker feeds shared frame slots to the render worker. CPU is worker elapsed time from copying a ready slot through submission and flush, including stalls, excluding fetch, query polling and screenshots. GPU is EXT_disjoint_timer_query_webgl2 elapsed time. Screenshots are read after the last submission. Filtering can differ for single-level compressed textures and clamp-to-border. The comparison checks the final frame, not pixel identity throughout the sequence. Statistics reuse [nfsu2-web](https://github.com/th0mk/nfsu2-web/blob/9e0230212776f6c9a4d0db30c1963e9730138553/web/tools/stats.mjs) with [MIT notices](measure/replay/LICENSE.nfsu2-web).

```sh
setsid --fork --wait prlimit --as=3221225472 bash measure/replay/capture.sh
bash measure/replay/drive.sh capture
setsid --fork --wait prlimit --as=6442450944 bash measure/replay/build-web.sh
python3 measure/replay/bench.py capture gl1 51 300
python3 measure/replay/check.py capture gl1
```

[WebGL2 samples](.bench/gl1/result.json) and [image](.bench/gl1/5400.png) are local. Both p95 limits were exceeded. The WebGPU comparison below uses the same trace.

```text
captured 451 measured 300 range 5101 5400
draw packets, texture uploads, payload bytes, trace bytes 492049 7 3435424466 676555852
texture upload frames 5104 5298 5315 5363 5368 5378
{'info': {'device': 'ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL ES 3.2)', 'timer': True, 'bc': True, 'float': True, 'isolated': True}, 'disjoint': False, 'cpu': {'n': 300, 'mean': 21.942283333282298, 'p50': 19.489999999757856, 'p95': 38.21750000016764, 'p99': 45.056900000367285, 'max': 83.3500000005588}, 'gpu': {'n': 300, 'mean': 19.28484483666666, 'p50': 16.655833, 'p95': 30.802976450000003, 'p99': 37.23275175, 'max': 69.352656}}
cpu p95 ms 38.21750000016764
gpu p95 ms 30.802976450000003
final RGB (540, 960, 3) mean absolute error 0.10648598251028807 p99 1.0 max 233.0
errors 0
```

## Stage 1 gate | Stop and wait

**Over budget.** WebGPU cleared the GPU limit and exceeded the CPU submission limit. WebGL2 exceeded both. No Stage 2 work has started. Keep the revised Stage 2 gate at the top of this file. The browser measurements are renderer replay, not a five-minute game benchmark.

The WebGPU run used the Intel Vulkan driver to match the WebGL2 hardware. Chrome required explicit WebGPU flags for this test. The compiled C++ frontend reconstructs packets and stages geometry and constants. The JS bindings issue WebGPU calls and build pipelines using a private copy of sm3.mjs with integer loop support added for this trace. The game JS runtime is unchanged. WebGPU CPU elapsed time runs from encoder creation and packet copy through queue submission. Timestamp queries bracket the GPU upload copies and rendering. The final readback is outside timing. The two APIs can stall differently. Neither CPU figure includes network fetch, waiting for a free timing slot, or game simulation.

The replay is specific to these observed commands. WebGPU starts with resource history and ignores pre-roll color fills and blits, uses full-surface blits during driving and approximates sampling and HUD state. The measured draw and texture counts agree with the native capture. Final images are visually close with localized differences. No claim of an exact match across all frames. See [WebGPU samples](.bench/gpu3/result.json), [worker log](.bench/gpu3/log) and [image](.bench/gpu3/5400.png). Use fresh output directory names when rerunning the harness. The local evidence page is generated for the original run names.

```sh
setsid --fork --wait prlimit --as=6442450944 bash measure/replay/build-gpu.sh
VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.x86_64.json CHROME_FLAGS="--headless=new --enable-unsafe-webgpu --enable-features=Vulkan --use-angle=gl" python3 measure/replay/bench.py capture gpu3 51 300 gpu
python3 measure/replay/check.py capture gpu3
python3 measure/evidence.py
```

```text
captured 451 measured 300 range 5101 5400
draw packets, texture uploads, payload bytes, trace bytes 492049 7 3435424466 676555852
texture upload frames 5104 5298 5315 5363 5368 5378
{'info': {'device': 'intel gen-12lp', 'timer': True}, 'stats': {'draws': 492049, 'skipped': 0, 'pipelines': 211, 'groups': 2372, 'uploads': 7}, 'cpu': {'n': 300, 'mean': 12.470216666689764, 'p50': 12.275000000372529, 'p95': 15.41599999917671, 'p99': 17.272099999561902, 'max': 23.37000000011176}, 'gpu': {'n': 300, 'mean': 7.819149726666668, 'p50': 7.5523745, 'p95': 10.5776625, 'p99': 13.69336499, 'max': 13.961736}}
cpu p95 ms 15.41599999917671
gpu p95 ms 10.5776625
final RGB (540, 960, 3) mean absolute error 0.23490869341563786 p99 3.0 max 233.0
errors 0
```
