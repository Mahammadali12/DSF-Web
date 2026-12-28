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

## User waiver and pre-Stage 2 measurements

Stage 1 remains **FAIL**. The user waived it for continuation. Retire WebGL2 and use WebGPU. Before Stage 5 can be complete, WebGPU render p95 must be ≤15 ms in three runs. Stage 2 now uses critical-path guest CPU milliseconds times Wasm / original machine-code time, with a 25 ms limit. Stop at that gate.

### A. Process reconciliation

The older waits run measured only leader perf IPs. The fresh isolated all2 run records process-wide perf IP samples using the monotonic clock and thread IDs, scheduler runtimes, run-queue delays, process CPU clocks bracketing both task scans and a memory-buffered trace of bridge calls. See [log](.bench/all2/run.log), [CPU clocks](.bench/all2/cpu.json), [addresses](.bench/all2/counts.tsv), [samples](.bench/all2/samples), [hot disassembly](.bench/all2/hot.asm) and [driving](.bench/all2/grid.jpg). The loader log supplies CreateThread starts, with the PE entry for the leader. Off-CPU includes ready time and scheduling at the measurement barriers. It is wall interval minus scheduler runtime, not proof of a particular wait. Ready is reported separately. Task snapshots and CreateThread records are checked for churn. Sleeping tasks can have no samples. The symbol-free PE counts are by instruction address. Other samples include the bridge and probes.

```sh
setsid --fork --wait prlimit --as=3221225472 bash measure/path/build.sh
ulimit -c 0
ALL_THREADS=1 PROFILE=1 python3 measure/run.py all2
python3 measure/path/summary.py all2 >.bench/all2/summary
python3 -m pip install --target .bench/deps --only-binary=:all: capstone==5.0.9
PYTHONPATH=.bench/deps driver-wasm-port/.venv/bin/python measure/path/hot.py all2 >.bench/all2/hot.asm
```

```text
frame range 2651 2800 leader 30844 wall ms/f 14.24710066 outside interval 12
thread changes set() untracked set()
TID Start CPU/f offCPU/f ready/f PE nonPE top PCs(samples)
30844 00c2fbd0 2.879682 11.367419 0.015727 1283 11 00bdd0d4(24) 00bb5c0e(24) 00baee24(21)
30845 00922c90 2.564729 11.682372 0.046975 1114 15 0040b1f1(41) 0040b1ef(41) 00bc6ed2(37)
30846 00922c90 2.060964 12.186137 0.036651 888 16 0040b1ef(64) 0040b1f1(61) 0040b1e7(29)
30847 00922c90 2.094386 12.152714 0.056705 905 13 0040b1f1(64) 0040b1ef(62) 0040b1e7(32)
30848 00922c90 0.356659 13.890442 0.065228 105 11 0091f48f(3) 0091bbd3(3) 004085f3(2)
30849 00922c90 0.233097 14.014004 0.052294 50 11 00bc85cb(2) 0041798a(1) 0040b7b4(1)
30850 00922c90 0.246654 14.000447 0.055602 59 9 004085f7(3) 00408611(2) 00bc8604(1)
30851 00922c90 5.527535 8.719565 0.051754 363 1318 00baf83c(37) 00bc4acb(31) 00408f7c(24)
30852 00922c90 0.000000 14.247101 0.000000 0 0
30853 00922c90 0.000000 14.247101 0.000000 0 0
30854 00c9fdb0 0.094576 14.152525 0.070494 0 11
30868 00c65560 0.000000 14.247101 0.000000 0 0
30869 00c7a090 0.598952 13.648149 0.007368 251 4 00c69614(12) 00c80031(5) 00c6975b(5)
30870 00922c90 0.000000 14.247101 0.000000 0 0
30987 00922c90 0.112893 14.134208 0.000378 44 1 00425bd4(3) 00425bfe(2) 007691e5(1)
sum ms/f 16.770126546666667 clock ms/f bounds 16.76999444 16.770448566666666 core equivalents 1.1770904794510426
creates 14 nonleader tasks 14 unmatched create set()
samples in PE 5062 outside PE 1420
outside PE symbols [('draw_indexed', 349), ('send_bytes', 335), ('fx_vectors', 119), ('fx_matrix', 109), ('record_draw', 103), ('fill_constants', 103), ('note.part.0', 69), ('fx_vector', 68), ('run_pre', 66), ('Sleep', 36), ('WaitForMultipleObjects.part.0', 11), ('upload', 10), ('fx_scalar', 8), ('write_all', 6), ('fx_matrices', 3)]
process minus leader ms/f 13.890444653333333
```

The hot worker IPs are inside a four-component x87 square-root, divide and store sequence. Leader samples include a conditional over records, a fixed-size exchange and a linked-list lookup. Present includes a vtable tail jump. Sleep callers include an atomic counter retry on the leader and worker loops that poll for jobs with sleep. The sampled top PCs do not establish that the remaining code has no spins. The earlier 2.968 ms was only the leader in a different run. CPU across tasks overlaps on separate cores.

### B. Frame dependencies

`python3 measure/path/critical.py all2 | tee .bench/all2/critical.log` generates `.bench/all2/dependencies.csv` in ns. Pair wait entry and return by TID and handle, then look for release calls on other threads inside that interval. Empty tuples mean no observed release inside, including timeouts and already available objects. Durations below are clipped at the end snapshot for waits entered inside the window.

```text
waiter/handle/releasers (30851, '0x1000', (30844,)) count 150 wall ms/frame 0.018394786666666666
waiter/handle/releasers (30851, '0x1017', (30845,)) count 97 wall ms/frame 0.4388854466666667
waiter/handle/releasers (30851, '0x1017', (30846,)) count 25 wall ms/frame 0.06538429333333333
waiter/handle/releasers (30851, '0x1017', (30847,)) count 28 wall ms/frame 0.059162106666666665
waiter/handle/releasers (30869, '0x1030', ()) count 156 wall ms/frame 10.406918486666667
waiter/handle/releasers (30869, '0x1030', (30844,)) count 97 wall ms/frame 3.24712314
waiter/handle/releasers (30844, '0x1001', (30851,)) count 150 wall ms/frame 9.426411173333333
waiter/handle/releasers (30844, '0x1037', ()) count 20 wall ms/frame 0.00034400666666666664
waiter/handle/releasers (30844, '0x102e', ()) count 11 wall ms/frame 8.51e-05
waiter/handle/releasers (30987, '0x1036', (30844,)) count 20 wall ms/frame 14.043843433333333
Present 30851 reply-to-reply frames 2651 2799 count 149
wall ms/f 14.155605080536914
presentCPU ms/f 5.526170523489933
leaderWall ms/f 0.0184195033557047
workerWall ms/f 0.5650575570469799
writeWall ms/f 9.067231140939597
replyWall ms/f 0.6538041006711409
pollWall ms/f 0.0013172013422818793
apiCPU ms/f 1.7506416107382552
producerWindow ms/f 0.6040735503355704
activeCPU ms/f 3.775528912751678
tailCPU ms/f 3.7565852751677853
pathCeiling ms/f 4.360658825503356
worker releases {30845: 96, 30846: 25, 30847: 28}
```

The recurring chain starts with Present (30851) returning from the renderer, releasing the leader (30844) on 0x1001, waiting for the leader on 0x1000, then waiting on 0x1017. The latter has a single observed releasing worker per blocking call, identified in the CSV. Other contacts with the leader are sporadic. The 0x1001 wait overlaps rendering. Adding it to the Present waits would double count. The last snapshot deliberately stalls the reply so it is omitted from reply-to-reply measurements.

For the observed frame interval use a conservative ceiling on serial guest work. Charge the entire elapsed time up to return from the last dependency, then charge Present thread CPU up to the next reply excluding clocked socket operations. This includes scheduling during the prefix, native D3D code and probe overhead. It bounds exposed work between replies only. Jobs already running before the reply can overlap a previous frame, and removing renderer backpressure can expose different work. Neither the bound nor the process total is an exact PE-only CPU measurement. No conversion of sampled IP proportions to milliseconds.

### C. WebGPU buffer upload audit

```sh
setsid --fork --wait prlimit --as=3221225472 bash -ec 'g++ -I.bench/web-src/native-port measure/replay/layout.cpp -o .bench/layout; .bench/layout > .bench/layout.json'
node measure/replay/audit.mjs >.bench/uploads.log
cat .bench/uploads.log
```

```text
matched frames 300 5101 5400
draws total 492049 mean 1640.1633333333334 min 1475 max 1956
indexed total 492049 mean 1640.1633333333334 min 1475 max 1956
reused total 370364 mean 1234.5466666666666 min 1095 max 1533
vertices total 2318511304 mean 7728371.013333334 min 6676664 max 12147560
indices total 488591190 mean 1628637.3 min 1445094 max 2552388
arena total 3274886864 mean 10916289.546666667 min 9418972 max 16506076
textures total 7 mean 0.023333333333333334 min 0 max 2
```

Replayed the same built commands.wasm with a comparison sink. An independent parser compared each recorded vertex stream and index payload byte for byte at its draw offset in flush, including dictionary hits. Each measured frame had both. See .bench/uploads.tsv for counts and bytes by frame. The actual gpu.mjs flush stages this entire arena (also contains constants and alignment padding) and encodes copyBufferToBuffer before the render commands. The texture counter is separate. This verifies the inputs to the timed run, without a new timing trial or GPU readback. Indexed counts refer to captured packets, including geometry uploaded for special passes. Stage 1 remains FAIL and waived. Only WebGPU continues.

### Stage 2. CPU risk gate

**PASS for the measured hot-function projection. Stop here.** The conservative projection is 16.410076 ms against the user limit of 25 ms. This is a projection for the selected functions on the observed dependency chain. Unmeasured code can have a higher slowdown, and jobs overlapping a previous frame may become exposed under different renderer backpressure. Stage 1 remains FAIL, waived. No Stage 3 work.

#### Commands and local evidence

```sh
python3 measure/path/table.py all2 | tee .bench/all2/table.md
objdump -d -Mintel .bench/all2/native-port/peloader >.bench/all2/host.asm
setsid --fork --wait prlimit --as=3221225472 bash measure/cpu/build.sh >.bench/stage2/build.log 2>&1
grep -E '^PE .text|\] .(guest|fixture) ' .bench/stage2/build.log
taskset -c 3 python3 measure/cpu/trial.py >.bench/stage2/trial.log
cat .bench/stage2/trial.log
PYTHONPATH=measure/path python3 measure/cpu/project.py all2 | tee .bench/stage2/projection.log
```

All times per frame below are ms. Off CPU is elapsed minus scheduler runtime, including run queue time (Ready). Wait APIs reports elapsed in paired sleep, synchronization and socket calls clipped to the window, including on-CPU portions. These columns overlap. A dash indicates no paired interval or no sample, including calls that can span the entire trace. Start is the PE entry for the leader and the recorded guest thread routine otherwise. Asterisks mark native host IPs. The hottest on Present are send_bytes (rep movs), draw_indexed and fx_vectors. See .bench/all2/counts.tsv for symbols and all IPs.

| TID | Start | CPU | Off CPU | Wait APIs | Ready | Top sampled IPs (hits), * outside PE |
|---:|---|---:|---:|---:|---:|---|
| 30844 | 00c2fbd0 | 2.8797 | 11.3674 | 11.3246 | 0.0157 | `00bdd0d4(24) 00bb5c0e(24) 00baee24(21)` |
| 30845 | 00922c90 | 2.5647 | 11.6824 | 11.6983 | 0.0470 | `0040b1f1(41) 0040b1ef(41) 00bc6ed2(37)` |
| 30846 | 00922c90 | 2.0610 | 12.1861 | 12.2183 | 0.0367 | `0040b1ef(64) 0040b1f1(61) 0040b1e7(29)` |
| 30847 | 00922c90 | 2.0944 | 12.1527 | 12.1876 | 0.0567 | `0040b1f1(64) 0040b1ef(62) 0040b1e7(32)` |
| 30848 | 00922c90 | 0.3567 | 13.8904 | 13.9831 | 0.0652 | `0091f48f(3) 0091bbd3(3) 0804e1c0*(3)` |
| 30849 | 00922c90 | 0.2331 | 14.0140 | 14.1100 | 0.0523 | `08052174*(3) 0805216f*(3) 00bc85cb(2)` |
| 30850 | 00922c90 | 0.2467 | 14.0004 | 14.0953 | 0.0556 | `004085f7(3) 0805216f*(3) 0804e1c0*(3)` |
| 30851 | 00922c90 | 5.5275 | 8.7196 | 10.3963 | 0.0518 | `0804ee74*(293) 08058f28*(142) 08050db1*(95)` |
| 30852 | 00922c90 | 0.0000 | 14.2471 | — | 0.0000 | — |
| 30853 | 00922c90 | 0.0000 | 14.2471 | — | 0.0000 | — |
| 30854 | 00c9fdb0 | 0.0946 | 14.1525 | — | 0.0705 | `08051c04*(9) 08051b7f*(1) 08051c08*(1)` |
| 30868 | 00c65560 | 0.0000 | 14.2471 | — | 0.0000 | — |
| 30869 | 00c7a090 | 0.5990 | 13.6481 | 13.6635 | 0.0074 | `00c69614(12) 00c80031(5) 00c6975b(5)` |
| 30870 | 00922c90 | 0.0000 | 14.2471 | — | 0.0000 | — |
| 30987 | 00922c90 | 0.1129 | 14.1342 | 14.1342 | 0.0004 | `00425bd4(3) 00425bfe(2) 007691e5(1)` |

#### Original machine code and fixtures

The selector ranks perf hits at decoded instructions in directly referenced, aligned functions after compiler padding. It matches instruction shapes and checks direct call closure. See .bench/stage2/rank and gen.log for candidates, decoded bodies and call targets. The six kernels are x87 reciprocal square roots, SSE scalar float vector transform, matrix transform calling that vector function four times, bit selection, chained lookup and SSE scatter. The filter excludes many functions, including indirect D3D dispatch. No unresolved call was stubbed in a timed body.

The i386 executable links the unmodified PE text section at its original address. The build checks the full section against Driver.exe. An initial link used the wrong radix and was corrected before timing. Sandbox SIGSYS blocked i386 syscalls, so timing used host execution. The lift uses the pinned nfsu2-web MIT source in build.sh, notice checked against measure/replay/LICENSE.nfsu2-web. Per-game NFS relocation and return-site data are disabled. The generated C shards are local, built separately with Clang -m32 and the Emscripten SDK Wasm compiler. No LTO. Only the original machine code is the gate denominator.

Each binary uses the same deterministic 256 rows and guest fixture addresses. The comparison covers the complete initial fixture and memory after each function including output pointers where applicable. It excludes scratch registers, internal stacks and flags. x87 uses default FNINIT precision and positive finite inputs, with double intermediates in the lift. The test does not prove full extended precision equivalence. Inputs are synthetic, not captured game state. Timings include the loop and calling convention. Chrome runs in a local worker. Each timed batch follows warmup and uses one call into Wasm for the entire loop. Medians are across separate batches on the same logical CPU, browser first and alternating original/native order thereafter.

```text
PE .text byte match 10252800 9c9bb34d2d4fceeed015e99d196e1e5426d9a5019684f663aead4dccf371d798
  [ 1] .fixture          PROGBITS        01dc0000 9c9000 0730d0 00  WA  0   0  4
  [ 2] .guest            PROGBITS        00401000 001000 9c7200 00  AX  0   0  1
Google Chrome 159.0.8154.112 {'cases': 6, 'rounds': 9}
affinity {3}
all fixtures byte-identical 471248 bytes each, SHA256 of initial + outputs 428cb244c73ffc43cb4b64d67e098abce501b93e8320f4a790b93a433c66d3a0
ns per 1048576 calls {'original': [[13551982, 14646928, 53594264, 10142863, 5210134, 15700453], [12488226, 10663917, 36503781, 5950361, 2848495, 14683294], [12340744, 11426454, 40784207, 6108446, 3115629, 14449225], [11910000, 10473497, 35259405, 5990224, 2842006, 13995546], [11974239, 10051484, 35120173, 5643450, 2892906, 13608182], [12185596, 10686982, 36163663, 5978780, 2849791, 14167307], [12402596, 10483729, 36224392, 6316775, 2935003, 13873450], [12229663, 11001026, 36585869, 6227949, 3083947, 14372991], [12551538, 10118400, 35930120, 5721221, 3387454, 14138394]], 'native': [[26296164, 40439106, 152759008, 19870513, 8545314, 58188010], [20098443, 35015851, 203440288, 20095752, 8103198, 54659629], [19636795, 33562388, 143985652, 18936709, 7813171, 51081846], [18889053, 34113190, 146963047, 19408417, 7640241, 50096391], [19208959, 32570175, 152502286, 18513386, 7445569, 49800009], [18363718, 33659920, 144819347, 18455472, 7834557, 53183712], [18335723, 32547772, 145642304, 18610473, 7424582, 49071552], [18865500, 33089316, 146280501, 19515937, 7770515, 50953674], [19395776, 33656119, 152269338, 18852329, 7526246, 51315842]], 'wasm': [[17450000, 31670000, 146885000, 16545000, 6640000, 41750000], [16075000, 32850000, 136320000, 14165000, 6005000, 29060000], [15195000, 32100000, 135690000, 13990000, 6210000, 29330000], [15035000, 31885000, 133800000, 13320000, 5710000, 28030000], [14380000, 30690000, 133160000, 13375000, 5735000, 27850000], [18510000, 34900000, 172320000, 13955000, 6100000, 28485000], [14570000, 31635000, 132770000, 13590000, 5785000, 27925000], [14480000, 30585000, 144985000, 13700000, 5840000, 28670000], [14550000, 30955000, 137935000, 13995000, 6405000, 30360000]]}
worker signatures Counter({(30845, '0xbc8d75', '0xbbbf6f'): 96, (30847, '0xbc8d75', '0xbbbf6f'): 28, (30846, '0xbc8d75', '0xbbbf6f'): 25})
sleep already in progress 145 of 149
sleepOverlap ms/f 0.5187340604026845
presentBefore ms/f 0.020233812080536914
leaderCPU ms/f 0.004383449664429531
workerCPU ms/f 0.03313993959731544
presentAfter ms/f 3.7565852751677853
chainCPU ms/f 3.814342476510067
ceiling ms/f 4.360658825503356
case IP allHits presentHits original_ns lifted_ns wasm_ns W/O W/L chain_ms ceiling_ms
root 0040b1c0 471 0 11.769051 18.319091 14.338493 1.218322 0.782708 4.647097 5.312687
vector 00408f70 77 47 10.169904 32.096976 30.202866 2.969828 0.940988 11.327941 12.950407
matrix 0040a5d0 4 2 34.546272 140.154883 130.004883 3.763210 0.927580 14.354172 16.410076
mask 004085d0 169 0 5.712723 18.059453 13.308525 2.329629 0.736928 8.886003 10.158718
lookup 00baee00 28 0 2.799037 7.410541 5.726814 2.045995 0.772793 7.804124 8.921884
scatter 00bc6ec0 246 0 13.510997 48.715445 27.341843 2.023673 0.561256 7.718983 8.824549
PE coverage 995 5062 Present 49 363
equal calls W/O 2.8140249531389623 chain ms 10.733654908717194 ceiling ms 12.271002747092085
slowest measured W/O 3.7632101596073717 chain ms 14.354172359824625 ceiling ms 16.410075594715778
ceiling break-even W/O 5.733078647150117
```

#### Interpretation

The CSVs .bench/all2/dependencies.csv and .bench/stage2/chain.csv identify each replying thread, worker release, and duration in ns. On each complete interval the worker's previous recorded event was a return from Sleep(1). Sleep overlap accounts for most of the blocking worker wait. Charge Present before the worker wait excluding the first blocking wait, the leader from wake to signal, the worker from wake to signal, then Present CPU excluding socket operations. This measured chain includes native shims, probes and any residual spins. The clocks cannot isolate pure guest CPU, and sample counts were not converted into CPU milliseconds.

For a conservative test, replace the whole prefix with elapsed time through the return from the worker wait. This bounds serialized guest work exposed inside that prefix even if it was not observed by the probes. The remaining Present CPU includes non-socket native work. Multiply this upper bound on exposed guest CPU by the largest of the six median Wasm/original ratios. This passes even charging all of those host costs at that ratio. The equal-call mix is shown for sensitivity only. Neither mix describes the distribution of all gameplay code. The coverage counts above are sample counts, not a guarantee on untested instructions. This is not a measured full-frame Wasm time.

### Stage 2 decision and risk note

User accepted the gate. Sensitivity using the whole Present thread from .bench/all2/summary and the releasing worker segment and maximum measured ratio from .bench/stage2/projection.log:

- Whole Present thread × 3.763 = 20.8 ms.
- Main + Present + releasing worker in series = (2.879682 + 5.527535 + 0.033140) × 3.763 = 31.8 ms. This would fail the 25 ms gate.

Preserving overlap matters. These are serial cost scenarios, not observations of the full Wasm game.

## Stage 3. Thread risk gate

**PASS on the browser toy in two fresh Chrome profiles. Stop here.** The accepted Stage 2 risk and waived Stage 1 failure stand. No Stage 4 work.

### Reproduction

Use the Stage 2 local lift, native worker trace and upload audit. Fresh run directories must be unused. The sandbox requires host execution for Chrome. Builds use the Emscripten SDK, two compiler/Binaryen jobs and a 6 GiB address space limit outside the session. The generated shards, PE-derived table dimensions, Wasm module and raw traces remain local. The nfsu2-web license is verified against measure/replay/LICENSE.nfsu2-web.

```sh
mkdir -p .bench/stage3
setsid --fork --wait prlimit --as=6442450944 bash measure/threads/build.sh >.bench/stage3/build.log 2>&1
python3 measure/threads/run.py final1 && python3 measure/threads/run.py final2
for name in final1 final2; do
  python3 measure/threads/report.py "$name" >.bench/stage3/$name/summary
  cat .bench/stage3/$name/summary
done
magick -font 'DejaVu-Sans' .bench/stage3/final1/timeline.svg .bench/stage3/final1/timeline.png
```

### What ran

- Emscripten pthreads, shared Wasm memory, COOP/COEP, game main proxied to a worker. Blocking on the browser main thread is disabled. The page measures a 5 ms heartbeat, splitting startup from active testing at a main-thread marker. The server binds to loopback and records final results. It carries no per-frame traffic.
- The stress phase suspends a lifted matrix caller inside a nested call. A second pthread uses its own guest CPU and stack to execute the vector callee through the shared dispatch table. The other three nested calls use local indirect dispatch. Each round validates every matrix element, return pointer and stack state. Two threads increment an atomic and a separately protected counter under a recursive mutex. Monotonic event sequences use acquire/release plus Wasm wait/notify, with a 5 s timeout. The server spins on an atomic consumption acknowledgment with a short timed fallback. Counts of actual waits and notifications can differ because a predicate can already be satisfied or a thread can recheck it. All sequences completed and both counters matched. Raw stress columns are iterations, protected, atomic, caller and server blocked rounds, request and reply notify counts, spin iterations, fallback waits and total ms.
- The direct baseline retains four original calls from the Stage 2 matrix lift. The indirect variant routes those same calls through the MIT dispatch mechanism. The selector derives the target and text range from the lift and PE, validates the table and aborts on missing dispatch. The generated Wasm disassembly confirms actual direct and indirect calls. Local timings include amortized caller work. The separate cross-thread comparison changes only the remote dispatch across alternating batches. Each reported round includes one remote call, three other local indirect calls, synchronization and checks. Scheduling noise is larger than the small local dispatch difference.
- The frame phase runs six pthreads. Present requests a main-thread handoff. Main acknowledges, assigns one polling worker and runs independent lifted work. Present waits for that worker, verifies its result, then runs its own lifted work and publishes to the render consumer. The worker schedule repeats the 149 complete Stage 2 intervals with TIDs mapped to slots in ascending order. Each idle worker polls after a 1 ms Wasm timed wait. Work amounts are synthetic fixed loops, not a simulation of the full game's CPU load. Timeline overlap is the intersection of the measured lifted work intervals only. It does not establish simultaneous CPU residency during every instant of the intersection.
- A three-slot single-producer/single-consumer ring uses the exact 300 captured arena lengths from Stage 1, with a changing deterministic payload. The consumer checks sequence, length and every word before releasing each slot. The measured ring cost includes reserving space, writing the header and payload, publishing and releasing. The consumer reads in place. Generation, full validation and consumer wake latency are reported separately. No GPU submission is included. Four extra publications deliberately stall the consumer after the measured window. The fourth encounters a full ring and waits until a slot is released. No torn read, lost update, timeout, missing target or deadlock occurred.
- Each run directory holds result (raw per-batch, per-sleep and per-frame records), browser (heartbeat and long tasks), timeline.csv (ms), timeline.svg and summary. The SVG shows the first sequence covering all three workers plus one frame. Percentiles use nearest rank. Wake latency runs from immediately before signaling to the first timestamp after a blocked wait. Job pickup runs from assignment to polling detection. The cross-worker clock uses Emscripten's time origin plus performance.now(). Raw readings include minima down to −0.005127 ms due to clock granularity. Treat differences around 5 microseconds as unresolved. Sleep duration includes timer overshoot. Neither run had a sleep over 1.5 ms.
- Both runs completed one million nested calls, then additional matched dispatch batches. Both have positive overlap on all 300 frames. Startup heartbeat gaps reached 46.160 and 54.220 ms. Active maxima were 7.440 and 6.905 ms, with no reported long tasks. The full-game scheduling and WebGPU interaction remain open risks.

### Raw build and measurement output

```text
trace worker IDs [30845, 30846, 30847] repeating period 149 sizes 300 mean 10916289.546666667 max 16506076
vector target 0x408f70 caller sub_0040a5d0 text 0x401000 10252657
Google Chrome 159.0.8154.112
final1
Wasm direct / indirect / server indirect / server atomic loads / publish copies 4 4 1 6 1
stress 1000000 2000000 2000000 538458 993365 993365 538461 184567844 436 2141.655029
stress us/round including matrix, nested RPC, locks and correctness checks 2.1416550290000003
combined 1294912 2589824 2589824
worker 0 194 2075
worker 1 50 2079
worker 2 56 2079
ns per inner call including amortized lifted caller
metric n mean p50 p95 p99 max min
direct                         9 35.465022 35.353004 36.268496 36.268496 36.268496 34.732744
indirect                       9 37.944565 37.594233 39.357693 39.357693 39.357693 36.525539
median ratio 1.0633956897907955 delta ns 2.2412281036376953
us per full round, only remote vector dispatch varied
direct RPC                     9 2.333545 2.190545 2.970889 2.970889 2.970889 1.793221
indirect RPC                   9 2.317707 2.184451 3.625482 3.625482 3.625482 1.502082
remote median ratio 0.9972177682446697
browser isolated True long tasks []
bytes 3274886864 mean 10916289.546666667 full 0.0 max occupancy before write 0.0 pressure wait ms 4.594971000000442
ms n mean p50 p95 p99 max min
browser interval            1097 5.031477 5.000000 5.100000 5.250000 46.160000 1.345000
active browser interval     1091 4.997580 5.000000 5.095000 5.235000 7.440000 2.550000
sleep(1)                    6233 1.068704 1.064941 1.094971 1.159912 1.340088 1.004883
sleep >1.5ms 0 >2ms 0
main wake                    300 0.051782 0.034913 0.129883 0.139893 0.159912 0.009765
Present wake                 300 0.012361 0.005127 0.055175 0.070069 0.080078 -0.005127
poll latency                 300 0.509555 0.490235 0.990234 1.050293 1.140137 0.000244
worker -> Present            300 0.026595 0.009765 0.094971 0.114746 0.119873 -0.005127
render wake                  300 0.049028 0.030030 0.120117 0.139892 0.145019 0.010010
mainWork                     300 3.534309 3.244873 5.114990 5.350097 5.405030 3.025147
presentWork                  300 4.166367 3.929931 5.434814 5.659912 5.750000 3.305176
overlap                      300 2.938853 2.725098 4.679932 5.194824 5.329834 1.820069
handoff                      300 0.064990 0.044922 0.159912 0.185058 0.190186 0.010010
jobWait                      300 0.586702 0.584961 1.080078 1.169922 1.199952 0.054932
fill                         300 1.215508 1.074951 2.039795 2.425049 2.649903 0.714844
copy                         300 1.307628 1.194824 2.165039 2.584961 2.729980 0.979980
sync                         300 0.007299 0.005127 0.015137 0.025146 0.094970 0.000000
ring                         300 1.314927 1.199952 2.189941 2.584961 2.734863 0.979980
validate                     300 2.485880 2.465088 2.955078 3.449951 3.739990 1.960205
elapsed                      300 7.347564 7.064942 9.165039 9.975098 10.000000 6.024902
overlap positive 300 of 300
final2
Wasm direct / indirect / server indirect / server atomic loads / publish copies 4 4 1 6 1
stress 1000000 2000000 2000000 291404 995971 995971 291405 129434738 350 1830.140137
stress us/round including matrix, nested RPC, locks and correctness checks 1.8301401370000001
combined 1294912 2589824 2589824
worker 0 194 2084
worker 1 50 2088
worker 2 56 2089
ns per inner call including amortized lifted caller
metric n mean p50 p95 p99 max min
direct                         9 34.487030 34.332275 35.438221 35.438221 35.438221 33.426563
indirect                       9 36.685676 36.725775 37.765596 37.765596 37.765596 35.848469
median ratio 1.0697157222222222 delta ns 2.3934993743896484
us per full round, only remote vector dispatch varied
direct RPC                     9 1.587793 1.493827 1.945496 1.945496 1.945496 1.430973
indirect RPC                   9 1.687724 1.628116 2.055675 2.055675 2.055675 1.405031
remote median ratio 1.0898961440178563
browser isolated True long tasks []
bytes 3274886864 mean 10916289.546666667 full 0.0 max occupancy before write 0.0 pressure wait ms 4.80004899999949
ms n mean p50 p95 p99 max min
browser interval             996 5.047239 5.000000 5.095000 5.240000 54.220000 0.145000
active browser interval      988 4.997034 5.000000 5.090000 5.190000 6.905000 0.145000
sleep(1)                    6261 1.067857 1.064941 1.090088 1.160156 1.395020 1.010010
sleep >1.5ms 0 >2ms 0
main wake                    300 0.048168 0.034912 0.119873 0.134766 0.149902 -0.005127
Present wake                 300 0.026060 0.015137 0.070068 0.094970 0.100098 0.004883
poll latency                 300 0.536041 0.540039 1.020264 1.045166 1.095214 0.005371
worker -> Present            300 0.029556 0.010010 0.094971 0.109863 0.165039 -0.005127
render wake                  300 0.050773 0.040039 0.120117 0.130127 0.160156 0.005127
mainWork                     300 3.565114 3.300049 4.959961 5.214844 5.405030 3.064942
presentWork                  300 4.057471 3.944824 5.075196 5.704834 5.989990 3.304931
overlap                      300 2.922040 2.789795 4.260010 4.864990 5.319824 2.040039
handoff                      300 0.075010 0.055176 0.165039 0.185059 0.200196 0.010010
jobWait                      300 0.605101 0.614990 1.090088 1.155029 1.210206 0.020020
fill                         300 1.292643 1.080078 2.579834 3.215088 3.590088 0.645019
copy                         300 1.338285 1.264892 1.979981 2.604981 2.875000 0.984864
sync                         300 0.007524 0.005127 0.015137 0.020263 0.074951 0.000000
ring                         300 1.345810 1.270020 1.989990 2.614990 2.879883 0.995118
validate                     300 2.720714 2.559815 3.880127 4.289795 4.464844 2.104981
elapsed                      300 7.374983 7.155029 9.205078 9.510010 10.819824 5.840088
overlap positive 300 of 300
```

## Stage 4a. Whole-image discovery

Stage 3 accepted by the user. Stop after the 4a commit. Parts 4b, 4c and 4d remain separate stops. The 60 FPS gate applies to 4d. No code lifting, compilation or replacement was attempted in 4a.

**61,644 candidate function and handler entries. 9,723,337 unique instruction bytes. 454 unresolved indirect jumps.** See .bench/4a/unresolved_jumps.tsv for the complete list with VA, instruction bytes, operand, class, owning entry or entries and evidence. All addresses are image VAs unless designated otherwise. The raw map and derived tables stay local.

The earlier thread tables have been regenerated with the leader VA corrected. The loader reports the PE entry RVA in its header line, then logs the actual VA at the transfer. The reader adds the image base and checks that transfer. The leader address was the only difference in the CPU report. No CPU times changed.

### Commands

Use the existing driver-wasm-port Python environment with iced-x86 and pefile, the Stage 2 Capstone installation and pinned nfsu2-web MIT checkout, and the all2 profiling run. REA's native analysis provider was unavailable. The local scanner uses iced-x86 with the MIT lift.py switch recognizer and checks FF transfers independently with Capstone. run.sh checks the MIT license against the retained notice.

```sh
mkdir -p .bench/4a
python3 measure/path/table.py all2 >.bench/4a/table.md
python3 measure/path/summary.py all2 >.bench/4a/cpu-summary
grep -E 'imagebase=|jumping to entry point' .bench/all2/run.log
setsid --fork --wait prlimit --as=3221225472 bash measure/discovery/run.sh >.bench/4a/scan.log 2>&1
cat .bench/4a/scan.log
sha256sum .bench/4a/{map.bin,functions.tsv,blocks.tsv,unresolved_jumps.tsv,indirect_jumps.tsv,switches.tsv,issues.tsv} >.bench/4a/inventory.sha256
setsid --fork --wait prlimit --as=3221225472 bash measure/discovery/run.sh >.bench/4a/repeat.log 2>&1
sha256sum -c .bench/4a/inventory.sha256
```

```text
[loader] imagebase=0x00400000 size=0x019c0000 entry=0x0082fbd0
[loader] jumping to entry point 0x00c2fbd0
primary roots 3178 instructions 98163 covered 291792 switches 24 jumps 53
pointers roots 53355 instructions 2550548 covered 8605799 switches 930 jumps 1412
residual roots 62309 instructions 2893437 covered 9722303 switches 1025 jumps 1544
possible-cases roots 62310 instructions 2893806 covered 9723337 switches 1025 jumps 1560
jump classes Counter({'register': 401, 'IAT': 88, 'indexed': 35, 'memory': 9, 'absolute': 2})
case labels excluded from heuristic roots 666
image c79987b0548f7130337c3f295c8fe269e120ceddad55c1159e6f5cbc6aa26616 section b'.text' 00401000 00dc8171 exclusive 10252657
accepted starts 61644 roles {'heuristic': 5708, 'pointer': 24105, 'call': 29943, 'entry/export/TLS/thread': 153, 'handler/funclet': 1735} rejected 666
blocks 423535 shared blocks 1179 shared bytes 20300 cross-root edges 2909 unowned blocks 0
EH records 504 thread starts 4
indirect calls 18719 indirect jumps 1560 classes {'register': 401, 'guarded-table': 1018, 'indexed': 35, 'memory': 9, 'alternate-entry': 7, 'IAT': 88, 'absolute': 2} unresolved jumps 454
unique instruction bytes 9723337 percent 94.837241 table bytes 70278 remaining {'possible-CC-padding': 427224, 'possible-alignment': 15018, 'unknown': 16800}
counts.tsv unique 2635 missing 0
roots.txt unique 330 missing 0
observed.txt unique 5561 missing 0
elapsed=13.73 seconds peak=524372 KiB
Capstone exact match jumps 1560 calls 18719 table payloads checked 1025
instruction boundaries checked 2893806
issues {'external-root-export': 1, 'unconfirmed-FuncInfo': 2, 'breakpoint-or-padding': 196, 'call-pop-or-next': 10, 'explicit-breakpoint': 2, 'terminal': 17, 'possible-biased-table': 4, 'rejected-root': 666}
exception_map {'FuncInfo': 504, 'catch': 68, 'unwind': 1180, 'metadata-load': 504}
residual_ff {'alignment': 57, 'unclassified': 6}
pointer_status {'root': 26527, 'instruction': 1020, 'interior': 2163, 'unknown': 116, 'table': 12}
.bench/4a/map.bin: OK
.bench/4a/functions.tsv: OK
.bench/4a/blocks.tsv: OK
.bench/4a/unresolved_jumps.tsv: OK
.bench/4a/indirect_jumps.tsv: OK
.bench/4a/switches.tsv: OK
.bench/4a/issues.tsv: OK
```

### Interpreting the inventory

- The PE has one executable section. The denominator is its virtual size. Alignment and embedded tables are included in that denominator. Unique bytes count instruction spans once even when multiple roots share a tail. The partition check accounts for the entire section. The four scan checkpoints count provisional roots before removing switch labels. The final role breakdown assigns one role per entry, preserving multiple sources in functions.tsv and evidence.tsv.
- There is no authoritative symbol count. Initial roots include PE metadata, recorded thread starts, MSVC unwind and catch entries and prolog patterns. Closure follows calls, branches and switch cases. Pointer and residual passes include candidate callbacks, adjacent routines and weaker padding or prologue heuristics. Even direct calls may originate in speculative paths. A candidate is neither proof of a function boundary nor evidence that it executed. No historical block list or sampled IP was used to force a boundary.
- blocks.tsv gives exclusive ends, outgoing addresses and owners. edges.tsv lists direct transfers. shared_blocks.tsv and boundary_edges.tsv retain shared tails and potential transfers between entries rather than merging functions by address order. The block walk stops at another selected root. possible_cases.tsv contains provisional labels from unbounded indexed dispatch, including biased and backward tables. Those edges aid discovery only. Never hard-code an unproved target set. An indirect jump needs a runtime fallback even when a local guard was found.
- indirect_jumps.tsv includes all decoded indirect jumps. The final unresolved count includes seven alternate-entry sites with a bounded path. switches.tsv records guard sites, table ranges and ordered labels. The earlier jump classes line groups every recognized switch before the alternate-entry audit. Import thunks identify an IAT slot. indirect_calls.tsv is separate. Every decoded indirect site was independently checked at the selected instruction boundaries. Table payloads were compared with the PE and every bounded case destination had to start an instruction.
- exception_map.tsv records validated MSVC FuncInfo structures, actions and metadata loads. This does not validate runtime unwinding. pointer_candidates.tsv and pointer_status.tsv preserve raw references, including interior or data values. issues.tsv retains ambiguous stops, rejected roots, breakpoint entries and other exceptional cases. An explicit breakpoint and possible resume edge must retain trap behavior.
- residual_ranges.tsv separates probable CC padding, alignment and unclassified ranges. residual_ff.tsv also lists potential indirect opcode bytes in these ranges. Six occur in unclassified spans. There is insufficient evidence to count them as instructions. Static decoding cannot rule out further callbacks, unobserved indirect targets, embedded data that decodes as instructions or runtime-generated code. observation_misses.tsv compares instruction starts with the native profile and prior address lists.

## Stage 4b designs recorded before generation

4a accepted as provisional. The whole-image build will use the instruction map as the boundary authority for this experiment. No requirement that a provisional root have a unique tail or a contiguous body.

### Indirect transfers

Use one runtime router per guest thread context. Generate bounded C regions with a switch on guest PC, including an alternate entry at each selected instruction. Index the regions by guest address. Keep the guest return stack distinct from the host call stack. Evaluate indirect operands before pushing a return PC. A guest call enters a nested host invocation. Branches and tail jumps return a destination to the current invocation's dispatch loop, without pushing or popping a guest return address. A near RET pops exactly one guest return address, applies the encoded immediate stack adjustment once and checks the continuation. Call-to-next-instruction idioms push a guest PC without creating an extra host activation. A transfer into the middle of a routine enters the exact decoded instruction. It never restarts the prologue. Every indirect call and jump, including a table lookup, uses the destination actually read at runtime. Missing regions, switch holes, unsupported operations and invalid returns must log source and target and trap. With no port bindings in 4b, unbound external destinations also trap. No guessing at missing targets or silently skipping instructions.

### Per-thread non-local transfers

Use explicit unwind propagation through real C and Wasm calls, with thread-owned CPU, exception record and linked scope records. Each scope records a saved guest context, continuation, handler selection and cleanup action. Search for the destination before destroying any scope. SEH filters select a registration on the guest thread's exception chain. A C++ personality selects a catch using the throw type and active try state. A longjmp selects a still-live saved environment on the same thread. Nested host calls return an unwind status until the selected activation is reached. No intervening caller executes normal post-call code or RET cleanup. Run pending termination handlers and C++ unwind actions in reverse order exactly once as each scope exits. A jump uses the cleanup policy of the guest CRT. Restore the selected context including guest ESP, EBP, saved registers, handler chain and continuation, with the prescribed return value. Unknown personalities, stale destinations and unhandled exceptions fail closed. The 4b proof uses small explicit registrations and typed handler tokens on both targets. Decoding and invoking the game's actual OS and CRT personalities requires later integration and validation in 4c.

### Stage 4b pre-build projection

Systematic sampling takes one in every ten 256-byte regions across the entire section. The sample linked and passed its probes on both targets. Linear extrapolation by emitted guest bytes is a planning estimate. It scales even fixed overheads and helper code shared across multiple regions. Peak RSS is particularly unlikely to scale linearly with only two compiler jobs.

```text
guest byte sample 972398 of 9723337 percent 10.000661295602528 scale 9.999338748125767
ELF bytes sample 16189872 linear projection 161888014.417
Wasm bytes sample 9908272 linear projection 99076168.137
emit seconds sample 2.48 linear projection 24.798
dual compile+link seconds sample 9.55 linear projection 95.494
build tree peak KiB sample 218232 linear projection 2182175.694
```

### Stage 4b result — built and instantiated, stopped before 4c

Both targets compiled and linked all 527 units without warnings. Generation took 14.97 s. Combined compilation and linking took 73.59 s with a sampled process tree peak of 501,192 KiB. The full builds were smaller and faster than the linear projections. Helper reuse and bounded compiler concurrency limit how well the sample projects to the whole image.

| Full target | File bytes | Compile s | Link s | Startup through probes ms | Peak RSS KiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Static i686 ELF | 114,955,492 | 35.542 | 1.661 | 14.841 | 20,972 |
| Wasm in Chrome | 81,258,291 | 35.684 | 0.663 | 254.830 | 1,567,580 |

Native startup includes process creation, positive tests and exit. Its child high-water RSS can include launch overhead. Chrome used a fresh headless profile and a cross-origin isolated worker. Worker timing starts at localhost fetch and excludes browser launch. Fetch took 117.620 ms, V8 compilation 133.195 ms and instantiation 3.565 ms with 128 MiB shared linear memory. V8 may compile additional functions lazily. Chrome RSS includes the whole browser tree. RSS sums can count shared pages more than once and miss brief peaks. Sampling intervals were 10 ms for Chrome and 20 ms for the build. The time utility reports the largest individual process separately. These single launches measure probe startup only. The game entry point was never started.

**Coverage.** The byte partition in `.bench/4b/uncovered.tsv` covers every byte outside the provisional decoded map exactly once. Of 529,320 bytes, 442,242 are padding candidates, 70,278 are switch or remap data and 16,800 remain unknown. A transfer into any of these ranges traps. The generator uses the pinned nfsu2-web MIT lifter and CPU header with its license checked against `measure/replay/LICENSE.nfsu2-web`. It emits static C operations shared across identical expressions, with 256-byte regions to bound switch sizes. The build uses eager flags, generated units at -O0 and runtime units at -O1. Optimized lazy flags and throughput remain untested here.

The audit compared the emitted cases to the 4a map and indirect transfer manifests. Every provisional root and decoded instruction has an entry. All indirect calls and jumps, including unresolved jumps, use runtime dispatch. The largest switch has 125 instruction entries. The 204 explicit unsupported sites are listed with PC, bytes, disassembly and reason in `.bench/4b/full/traps.tsv`. No execution coverage is inferred from this audit.

**Runtime tests.** Machine-derived probes exercised a register call, tail jump, alternate entry and RET with stack adjustment. Negative tests logged source, destination and reason before trapping on a null target, a byte inside an instruction, an unsupported instruction and an unexpected return. Both targets propagated modeled SEH, C++ and longjmp transfers up three non-inlined host frames. They skipped a mismatched handler, checked cleanup order 3 → 2 → 1, restored guest ESP, EBP, EBX, EIP and the scope chain, and checked EAX including longjmp with zero. The scope test uses explicit tokens and cleanup records. Actual Windows filters, C++ personality routines, CRT environments and game callbacks remain unbound. Differential execution against the original is pending 4c.

**Reproduction.** Use the 4a outputs, pinned local MIT checkout and toolchain from earlier stages. Preparation extracts local i686 RPM files if necessary. The initial i686 link lacked an atomic helper. The measured clean builds use aligned CMPXCHG8B on i686 with an explicit fault for misalignment. Each build requires a fresh output directory under `.bench/4b`. Preserve existing results separately before repeating. Per-unit and link command lines are recorded in each target's log directory. The build runs in a separate session with two compiler jobs and a 3 GiB per-process address-space limit. Run the probes separately with local Chrome and 32-bit execution enabled.

```sh
bash measure/full/prepare.sh
driver-wasm-port/.venv/bin/python measure/full/account.py | tee .bench/4b/account.log
setsid --fork --wait prlimit --as=3221225472 bash measure/full/all.sh sample-10pct
python3 measure/full/run.py sample-10pct | tee .bench/4b/sample-10pct/test.log
python3 measure/full/project.py sample-10pct | tee .bench/4b/projection.log
setsid --fork --wait prlimit --as=3221225472 bash measure/full/all.sh full
python3 measure/full/run.py full | tee .bench/4b/full/test.log
for k in sample-10pct full; do
  driver-wasm-port/.venv/bin/python measure/full/audit.py "$k" | tee .bench/4b/$k/audit.log
done
sha256sum .bench/4b/full/probe{32,.wasm}
```

Raw summaries follow in sample and full order. Complete generation logs and generated artifacts stay local.

```text
uncovered 529320 bytes {'padding-candidate': 442242, 'data': 70278, 'unknown': 16800} ranges 60633
decoded 9723337 text 10252657
sample-10pct
TOTAL {'instructions': 288982, 'guest bytes': 972398, 'indirect calls': 1905, 'indirect jumps': 143, 'explicit traps': 17} regions 3992 helpers 19809 sources 82
elapsed=2.48 peak_KiB=89648
native compile units 84 seconds 4.706758553998952
native link seconds 0.25199509899903205 bytes 16189872
wasm compile units 84 seconds 4.435345096000674
wasm link seconds 0.10761969099985436 bytes 9908272
elapsed=9.55 peak_KiB=100284
tree peak KiB 218232
native startup through tests and exit ms 0.7884179976826999 peak KiB 20988 probe=1 unwind=321
native negative 0 -4 trap source=0046a06f target=00000000 reason=1
native negative 1 -4 trap source=0046a06f target=00401002 reason=1
native negative 2 -4 trap source=004b5a3e target=004b5a3e reason=2
native negative 3 -4 trap source=00401054 target=0048e490 reason=3
Google Chrome 159.0.8154.112
Chrome process tree sampled peak RSS KiB 1434992
{"bytes":9908272,"isolated":true,"shared":134217728,"fetch_ms":17.16000000014901,"compile_ms":20.594999998807907,"instantiate_ms":1.5900000035762787,"startup_ms":39.900000002235174,"unwind":321,"probe":1,"traps":[[4628591,0,1],[4628591,4198402,1],[4938302,4938302,2],[4198484,4777104,3]]}
roots with switch arm 6131 of 61644
switch arms 288982 largest region arms 125 verified sites {'calls': 1905, 'jumps': 143, 'traps': 17}
trap classes {'cpuid': 4, 'int3': 1, 'stmxcsr': 4, 'wait': 4, 'int': 2, 'emms': 2}
native objects 84 warnings 0
wasm objects 84 warnings 0
full
TOTAL {'instructions': 2893806, 'guest bytes': 9723337, 'indirect calls': 18719, 'indirect jumps': 1560, 'explicit traps': 204} regions 39896 helpers 61495 sources 525
elapsed=14.97 peak_KiB=152384
native compile units 527 seconds 35.5416033649999
native link seconds 1.6611630020015582 bytes 114955492
wasm compile units 527 seconds 35.68432829399899
wasm link seconds 0.6628698919994349 bytes 81258291
elapsed=73.59 peak_KiB=490132
tree peak KiB 501192
native startup through tests and exit ms 14.840746996924281 peak KiB 20972 probe=1 unwind=321
native negative 0 -4 trap source=0040810c target=00000000 reason=1
native negative 1 -4 trap source=0040810c target=00401002 reason=1
native negative 2 -4 trap source=004b586a target=004b586a reason=2
native negative 3 -4 trap source=00401054 target=00404e30 reason=3
Google Chrome 159.0.8154.112
Chrome process tree sampled peak RSS KiB 1567580
{"bytes":81258291,"isolated":true,"shared":134217728,"fetch_ms":117.61999999731779,"compile_ms":133.19500000029802,"instantiate_ms":3.5650000013411045,"startup_ms":254.82999999821186,"unwind":321,"probe":1,"traps":[[4227340,0,1],[4227340,4198402,1],[4937834,4937834,2],[4198484,4214320,3]]}
roots with switch arm 61644 of 61644
switch arms 2893806 largest region arms 125 verified sites {'calls': 18719, 'jumps': 1560, 'traps': 204}
trap classes {'cpuid': 22, 'int3': 2, 'fnclex': 3, 'stmxcsr': 27, 'wait': 60, 'fnsave': 2, 'frstor': 2, 'repz ret': 1, 'ldmxcsr': 8, 'int': 16, 'fnstenv': 2, 'fldenv': 2, 'psubq': 1, 'unpcklpd': 17, 'shufpd': 3, 'emms': 8, 'rdtsc': 3, 'hlt': 1, 'mov': 1, 'pop': 1, 'pmuludq': 22}
native objects 527 warnings 0
wasm objects 527 warnings 0
67b014d91fc0c0ee5103c5978d19cf7e886f007c3b437991a4f967beb126523c  .bench/4b/full/probe32
cc26ad77eefcbf7a62c97316a8085d87392f2b77f0d8defb64f0c28bad2b7d1d  .bench/4b/full/probe.wasm
```

## Stage 4b.1 item 1 — optimized image

4b was accepted as a build result only. The original build used eager flags, -O0 generated C and -O1 runtime C. All image and runtime units now use -O2. Exact compiler invocations are below. The pinned MIT lift and X87PC=1 are unchanged. These are single launches through the positive probes with the same RSS definitions as 4b. The new probe also checks flags. File cache state was uncontrolled. Four compiler jobs were used here versus two in 4b, with the same per-process limit. Build wall time includes compilation and linking, with generation measured separately.

| Metric | 4b | 4b.1 |
| --- | ---: | ---: |
| Generated + runtime units per target | 527 | 552 |
| Generation s | 14.97 | 29.21 |
| Native bytes | 114,955,492 | 103,255,644 |
| Native compile + link s | 35.542 + 1.661 | 110.305 + 1.932 |
| Native startup ms | 14.841 | 2.943 |
| Native peak KiB | 20,972 | 20,656 |
| Wasm bytes | 81,258,291 | 59,249,435 |
| Wasm compile + link s | 35.684 + 0.663 | 57.965 + 0.825 |
| Chrome worker startup ms | 254.830 | 221.140 |
| Chrome process tree peak KiB | 1,567,580 | 1,500,944 |
| Dual build wall s | 73.59 | 171.14 |
| Build tree peak KiB | 501,192 | 482,316 |

Liveness propagates backwards over both direct branch successors, keeping incoming flags at calls, returns, indirect edges, unknown destinations and holes. Only definite arithmetic writes kill flags. Variable shifts, undefined bits and REP remain conservative. A per-PC constant mask participates in the translation cache key. The emitted C audit checked all mask-bearing helpers against the computed masks and checked all call barriers. Atomic operations retain eager flag computation. The decoded map and unsupported manifest match 4b. Both binaries passed every original probe plus all 64 flag patterns through a lifted indirect caller and a MOV leaf, and the outgoing arithmetic flags of a lifted ADD leaf. The probe PCs came from the instruction map and PE bytes.

Scalar guest accesses use volatile, byte-aligned types. The compiler check placed a generated MOV helper in a polling loop using each target's full optimization options and verified a volatile reload on the back edge. This covers caching of that load. Volatile alone provides no inter-thread ordering. LOCK still uses atomics with explicit alignment faults. No compiler warnings or out-of-memory failures were seen. Unexecuted paths, races and other possible undefined behavior remain unverified.

```sh
driver-wasm-port/.venv/bin/python measure/full/liveness.py
setsid --fork --wait prlimit --as=3221225472 bash measure/full/all.sh opt1
setsid --fork --wait prlimit --as=3221225472 python3 measure/full/check_opt.py opt1
driver-wasm-port/.venv/bin/python measure/full/audit.py opt1
python3 measure/full/run.py opt1
cat .bench/4b/{full,opt1}/{native,wasm}/{code0000,runtime}.log
sha256sum .bench/4b/opt1/probe{32,.wasm}
```

The preceding 4b section contains the baseline logs. The optimized build is under `.bench/4b/opt1`. Use a fresh directory to reproduce the build. The full optimized IR check is in `check.log`.

```text
clang -m32 -march=i686 -msse2 -mfpmath=sse -fno-pie -isystem .bench/4b/sys/usr/include -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full -I.bench/4b/full -O0 -c .bench/4b/full/code0000.c -o .bench/4b/full/native/code0000.o
clang -m32 -march=i686 -msse2 -mfpmath=sse -fno-pie -isystem .bench/4b/sys/usr/include -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full -I.bench/4b/full -O1 -c measure/full/runtime.c -o .bench/4b/full/native/runtime.o
driver-sf-web/boxedwine/runtime/emsdk/upstream/bin/clang --target=wasm32-unknown-emscripten --sysroot=driver-sf-web/boxedwine/runtime/emsdk/upstream/emscripten/cache/sysroot -pthread -matomics -mbulk-memory -msimd128 -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full -I.bench/4b/full -O0 -c .bench/4b/full/code0000.c -o .bench/4b/full/wasm/code0000.o
driver-sf-web/boxedwine/runtime/emsdk/upstream/bin/clang --target=wasm32-unknown-emscripten --sysroot=driver-sf-web/boxedwine/runtime/emsdk/upstream/emscripten/cache/sysroot -pthread -matomics -mbulk-memory -msimd128 -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full -I.bench/4b/full -O1 -c measure/full/runtime.c -o .bench/4b/full/wasm/runtime.o
clang -m32 -march=i686 -msse2 -mfpmath=sse -fno-pie -isystem .bench/4b/sys/usr/include -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full -I.bench/4b/opt1 -O2 -c .bench/4b/opt1/code0000.c -o .bench/4b/opt1/native/code0000.o
clang -m32 -march=i686 -msse2 -mfpmath=sse -fno-pie -isystem .bench/4b/sys/usr/include -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full -I.bench/4b/opt1 -O2 -c measure/full/runtime.c -o .bench/4b/opt1/native/runtime.o
driver-sf-web/boxedwine/runtime/emsdk/upstream/bin/clang --target=wasm32-unknown-emscripten --sysroot=driver-sf-web/boxedwine/runtime/emsdk/upstream/emscripten/cache/sysroot -pthread -matomics -mbulk-memory -msimd128 -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full -I.bench/4b/opt1 -O2 -c .bench/4b/opt1/code0000.c -o .bench/4b/opt1/wasm/code0000.o
driver-sf-web/boxedwine/runtime/emsdk/upstream/bin/clang --target=wasm32-unknown-emscripten --sysroot=driver-sf-web/boxedwine/runtime/emsdk/upstream/emscripten/cache/sysroot -pthread -matomics -mbulk-memory -msimd128 -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full -I.bench/4b/opt1 -O2 -c measure/full/runtime.c -o .bench/4b/opt1/wasm/runtime.o
liveness boundary and branch tests passed
liveness rounds 5 opaque boundaries 285860 direct branches 239373 arithmetic writers 427483 defined bits 2411687 dead defined bits 1138802
TOTAL {'instructions': 2893806, 'guest bytes': 9723337, 'indirect calls': 18719, 'indirect jumps': 1560, 'explicit traps': 204} regions 39896 helpers 73995 sources 550
elapsed=29.21 peak_KiB=231472
native compile units 552 seconds 110.30535630099985
native link seconds 1.9322067760003847 bytes 103255644
wasm compile units 552 seconds 57.965495083997666
wasm link seconds 0.8246654409995244 bytes 59249435
elapsed=171.14 peak_KiB=467892
tree peak KiB 482316
roots with switch arm 61644 of 61644
switch arms 2893806 largest region arms 125 verified sites {'calls': 18719, 'jumps': 1560, 'traps': 204}
trap classes {'cpuid': 22, 'int3': 2, 'fnclex': 3, 'stmxcsr': 27, 'wait': 60, 'fnsave': 2, 'frstor': 2, 'repz ret': 1, 'ldmxcsr': 8, 'int': 16, 'fnstenv': 2, 'fldenv': 2, 'psubq': 1, 'unpcklpd': 17, 'shufpd': 3, 'emms': 8, 'rdtsc': 3, 'hlt': 1, 'mov': 1, 'pop': 1, 'pmuludq': 22}
native objects 552 warnings 0
wasm objects 552 warnings 0
emitted masks checked 427761 zero 117713 partial 109279 all 200769 call barriers 206100 trap manifest unchanged
native 552 objects -O2 checked, poll helper ops0000.c op229
  %9 = load volatile i32, ptr %8, align 1
  br i1 %10, label %4, label %11, !llvm.loop !4
wasm 552 objects -O2 checked, poll helper ops0000.c op229
  %6 = load volatile i32, ptr %4, align 1
  br i1 %7, label %5, label %8, !llvm.loop !2
native startup through tests and exit ms 2.9428050002024975 peak KiB 20656 probe=1 unwind=321
native negative 0 -4 trap source=0040810c target=00000000 reason=1
native negative 1 -4 trap source=0040810c target=00401002 reason=1
native negative 2 -4 trap source=004b586a target=004b586a reason=2
native negative 3 -4 trap source=00401054 target=00404e30 reason=3
Google Chrome 159.0.8154.112
Chrome process tree sampled peak RSS KiB 1500944
{"bytes":59249435,"isolated":true,"shared":134217728,"fetch_ms":90.14999999850988,"compile_ms":124.37000000104308,"instantiate_ms":5.675000000745058,"startup_ms":221.14000000059605,"unwind":321,"probe":1,"traps":[[4227340,0,1],[4227340,4198402,1],[4937834,4937834,2],[4198484,4214320,3]]}
6d79ba6f578a4a0340629799040d4026a807a26421fcc706db4772950d03a0ed  .bench/4b/opt1/probe32
1fd8212b51c37e0fe83d3112d68d71683a09aca4f8b2690fc65d9c6a451876c3  .bench/4b/opt1/probe.wasm
```

## Stage 4b.1 item 2 — FAIL, stop at the 25 ms chain gate

The full optimized image projects to **57.040 ms** on the observed dependency chain, **65.210 ms** on the conservative ceiling and **126.218 ms** in series. The largest measured median Wasm / original ratio was 14.954150 for lookup. The equal-call ratio also fails at 29.428 ms on the chain. No waiver. Do not proceed to trap matching, handler binding or 4c.

Used the unchanged Stage 2 original executable, checked its guest section against Driver.exe, and reused the six entry points, inputs, argument layout, warmups, snapshots, timing loops, affinity and nine rounds. The benchmark relink added only the fixture harness to the exact optimized objects from item 1. It checked identical compile flags across all units, recorded object digests and verified the objects stayed unchanged through linking. The wrapper calls the normal full-image invoke path with guest ESP positioned for its return-address push. Measured time includes dispatch. No kernel adjustments or standalone lifts were used. The emitted link commands and per-object manifests are in `.bench/4b/opt1/bench`.

Every native and Wasm snapshot matched the original and the prior Stage 2 output. The dependency CSV also matched the original Stage 2 CSV exactly. For each case divide the median Wasm time by the median original time and multiply by the same measured CPU costs. The gate uses the highest ratio. The serialized case adds whole main and Present CPU and the releasing worker interval. These projections use the six fixtures. Game frame times remain unmeasured for this build. Lookup had no Present perf hits in the Stage 2 sample. Matrix, which did have Present hits, independently exceeds the chain limit at 31.107 ms. Both lifted targets show substantial overhead on those cases. This comparison does not isolate the individual costs of routing, helper calls or memory accesses.

```sh
d=.bench/4b/opt1/bench
setsid --fork --wait prlimit --as=3221225472 driver-wasm-port/.venv/bin/python measure/full/benchmark.py opt1 2>&1 | tee .bench/4b/opt1/relink.log
taskset -c 3 python3 -u measure/cpu/trial.py "$d" 2>&1 | tee "$d/trial.log"
PYTHONPATH=measure/path python3 measure/cpu/project.py all2 "$d" | tee "$d/projection.log"
sha256sum .bench/stage2/original.bin "$d"/{original,native,wasm}.bin
```

```text
entries.h 61a14080ca076f61cf7b4a25bd87df2ab7695a3f2ca4e9c26bddee4d1df358e9
scores.json 283ef68c5c3cd0319e896906dcec2a40200463758aa7688aed648f9fefade70e
original 82d527c391b196ffdb43439ab3af108c3fc0e954824b42a4e9af413611847188
original .guest matches PE .text 9c9bb34d2d4fceeed015e99d196e1e5426d9a5019684f663aead4dccf371d798
native image objects reused 552 manifest 1bac796abd46a1386f43dd42a42153906044c9fd69ca7104cd8d31b5bb69d03c
clang -m32 -march=i686 -msse2 -mfpmath=sse -fno-pie -isystem .bench/4b/sys/usr/include -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full -I.bench/4b/opt1 -O2 -DFULL_IMAGE -I.bench/4b/opt1/bench -c measure/cpu/bench.c -o .bench/4b/opt1/bench/native.o
.bench/4b/opt1/bench/native bytes 103735116 sha256 62f7f8352e2c2eb97cd729d7c028bceaef5069915f2798c6636f94b1f4b120b8
wasm image objects reused 552 manifest fe21639cc7c36469e1097ecf58cc9f4fb1ae8529207938ea5e38c16bb9704448
driver-sf-web/boxedwine/runtime/emsdk/upstream/bin/clang --target=wasm32-unknown-emscripten --sysroot=driver-sf-web/boxedwine/runtime/emsdk/upstream/emscripten/cache/sysroot -pthread -matomics -mbulk-memory -msimd128 -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full -I.bench/4b/opt1 -O2 -DFULL_IMAGE -I.bench/4b/opt1/bench -c measure/cpu/bench.c -o .bench/4b/opt1/bench/wasm.o
.bench/4b/opt1/bench/bench.wasm bytes 59251138 sha256 9bea649a88cfa4fac2be9aeffab9d72b167a1e9ccce6f7cf4a3cbd68b681cb04
Google Chrome 159.0.8154.112 {'cases': 6, 'rounds': 9}
affinity {3}
all fixtures byte-identical 471248 bytes each, SHA256 of initial + outputs 428cb244c73ffc43cb4b64d67e098abce501b93e8320f4a790b93a433c66d3a0
ns per 1048576 calls {'original': [[14055744, 12791962, 49726924, 8633130, 3657633, 16503817], [15321169, 12438571, 43285137, 6034173, 3412661, 17515568], [15793216, 12615422, 46541313, 6360744, 4558819, 17604989], [14719825, 11713629, 42487370, 7026972, 3539820, 18249306], [15821218, 14260532, 42411489, 6148162, 3329526, 17327601], [14940437, 12338037, 43381385, 6591713, 2851937, 16859800], [16101751, 14468270, 42658351, 7872565, 3604505, 17072057], [13919478, 13549115, 45101639, 7286068, 3308671, 19159893], [16099441, 14665623, 46839353, 6205537, 4672575, 17212806]], 'native': [[51512577, 93119165, 647084506, 78371904, 51961981, 181222494], [55742885, 102559072, 738146929, 70958471, 47097547, 167113387], [53845218, 104042828, 633288873, 72198845, 46747451, 174778769], [53495339, 100651081, 652345817, 75792114, 51633780, 184303813], [51677275, 114036699, 651116063, 77118878, 49952703, 185153268], [52727456, 92000724, 628202138, 71380684, 53213125, 186981725], [55612506, 103087145, 633759052, 74773089, 45840214, 174845584], [51646667, 97261544, 664301684, 67079143, 45074931, 182604602], [58220895, 102112769, 667185824, 75818165, 49493240, 176635383]], 'wasm': [[42670000, 75895000, 361480000, 120680000, 60460000, 191865000], [44175000, 81910000, 374885000, 69895000, 52935000, 169070000], [38690000, 75750000, 324170000, 69395000, 53665000, 169220000], [41515000, 73120000, 338060000, 64290000, 51220000, 191075000], [44900000, 80650000, 359955000, 80060000, 54735000, 168115000], [42775000, 72060000, 337785000, 68425000, 52545000, 158840000], [38490000, 74940000, 338190000, 67115000, 51875000, 171955000], [41985000, 78350000, 353790000, 67895000, 50420000, 167080000], [44415000, 79935000, 359230000, 69085000, 53050000, 163690000]]}
worker signatures Counter({(30845, '0xbc8d75', '0xbbbf6f'): 96, (30847, '0xbc8d75', '0xbbbf6f'): 28, (30846, '0xbc8d75', '0xbbbf6f'): 25})
sleep already in progress 145 of 149
sleepOverlap ms/f 0.5187340604026845
presentBefore ms/f 0.020233812080536914
leaderCPU ms/f 0.004383449664429531
workerCPU ms/f 0.03313993959731544
presentAfter ms/f 3.7565852751677853
chainCPU ms/f 3.814342476510067
ceiling ms/f 4.360658825503356
serialized ms/f 8.440357106263981 main 2.8796818933333332 Present 5.527535273333333 releasing worker 0.03313993959731544
case IP allHits presentHits original_ns lifted_ns wasm_ns W/O W/L chain_ms ceiling_ms serialized_ms
root 0040b1c0 471 0 14.611405 51.017131 40.693283 2.785036 0.797640 10.623079 12.144590 23.506694
vector 00408f70 77 47 12.199366 97.382325 72.379112 5.933023 0.743247 22.630580 25.871887 50.076830
matrix 0040a5d0 4 2 41.371713 620.952666 337.400436 8.155341 0.543359 31.107265 35.562661 68.833993
mask 004085d0 169 0 6.286347 71.309175 65.884590 10.480584 0.923929 39.976536 45.702250 88.459869
lookup 00baee00 28 0 3.375835 47.200432 50.482750 14.954150 1.069540 57.040250 65.209947 126.218368
scatter 00bc6ec0 246 0 16.524888 172.827238 161.237717 9.757265 0.932942 37.217551 42.548105 82.354804
PE coverage 995 5062 Present 49 363
equal calls W/O 7.715177762518108 chain ms 29.428330253398716 ceiling ms 33.64325800045182 serialized ms 65.11885545395955
slowest measured W/O 14.95415021102768 chain ms 57.04025035003486 ceiling ms 65.20994709562072 serialized ms 126.21836800178649
ceiling break-even W/O 5.733078647150117
same Stage 2 chain and fixture snapshots verified
4b.1 chain gate FAIL limit ms 25, slowest case lookup chain ms 57.04025035003486 ceiling ms 65.20994709562072 serialized ms 126.21836800178649
428cb244c73ffc43cb4b64d67e098abce501b93e8320f4a790b93a433c66d3a0  .bench/stage2/original.bin
428cb244c73ffc43cb4b64d67e098abce501b93e8320f4a790b93a433c66d3a0  .bench/4b/opt1/bench/original.bin
428cb244c73ffc43cb4b64d67e098abce501b93e8320f4a790b93a433c66d3a0  .bench/4b/opt1/bench/native.bin
428cb244c73ffc43cb4b64d67e098abce501b93e8320f4a790b93a433c66d3a0  .bench/4b/opt1/bench/wasm.bin
```

## 4b.2 — corrected 4b.1 result and diagnosis

**4b.1 remains FAILED.** The controlling input is the Stage 2 ceiling rounded as requested to 4.360659 ms. The previously reported 57.04 ms used the shorter observed chain. The corrected projection for lookup is **65.21 ms**. Use the highest median Wasm / median original ratio and the unchanged 25 ms gate for both permitted repairs. No 4c, trap matching or SEH/CRT integration.

| Case | PC | Original ns | Native ns | Wasm ns | Wasm / original | Ceiling ms |
|---|---|---:|---:|---:|---:|---:|
| root | 0040b1c0 | 14.6114 | 51.0171 | 40.6933 | 2.785036 | 12.1446 |
| vector | 00408f70 | 12.1994 | 97.3823 | 72.3791 | 5.933023 | 25.8719 |
| matrix | 0040a5d0 | 41.3717 | 620.9527 | 337.4004 | 8.155341 | 35.5627 |
| mask | 004085d0 | 6.2863 | 71.3092 | 65.8846 | 10.480584 | 45.7023 |
| lookup | 00baee00 | 3.3758 | 47.2004 | 50.4827 | 14.954150 | 65.2099 |
| scatter | 00bc6ec0 | 16.5249 | 172.8272 | 161.2377 | 9.757265 | 42.5481 |

### Where the kernels came from

Root, vector, matrix, mask, lookup and scatter were all generated. The handwritten selector in `measure/cpu/generate.py` chose sampled entries by decoded shape and called the pinned MIT lifter on each original entry. The fixture setup, wrappers and timing loops are handwritten. All six C bodies were regenerated from the PE and compared byte for byte with the original Stage 2 shards. The old standalone build used -O3. The image, diagnostic variants and round builds use the full -O2 flags.

### Lookup and mask

The Stage 2 C uses one function with a restricted CPU pointer, inline memory macros and direct labels. Its linked Wasm places both bodies inside run with zero calls in those two arms. The 4b.1 C uses the same arithmetic flag masks, but splits each body into page switches and separately compiled operations on the CPU context. The memory macros themselves are inline. The surrounding operations are calls. The full Wasm page objects show branch tables and relocations to those operations. Lookup has four static conditional transfers through tail. Mask crosses a page. The timed harness calls invoke, with no probe call in either body.

The diagnostic link kept all image objects. It added automatically derived variants and switched the page entries outside timing. Each Chrome sample measured 1,048,576 calls after warm-up. Fifteen interleaved rounds rotated order and direction. Every variant checked its complete fixture snapshot against Stage 2 before timing. Values are median ns per call saved versus the preceding variant. The explicit locals row is a separate comparison to the restricted context variant. Negative numbers are slowdowns. Effects depend on ordering and should not be summed across the two branches.

| Change | Lookup saved ns | Mask saved ns |
| --- | ---: | ---: |
| Inline operations accessing memory or stack | -0.83 | 8.86 |
| Inline remaining operations | 10.51 | 5.56 |
| Replace internal page routing with local branches | 9.67 | 16.44 |
| Add restrict to the context | -0.48 | -1.14 |
| Elide intermediate dead flag work | 4.03 | -0.14 |
| Inline guest return and stack cleanup | 3.87 | 10.06 |
| Bypass initial invoke and page lookup in diagnostic caller | 7.22 | 11.49 |
| Explicit general register and flag locals vs restricted context | 7.62 | 9.16 |

The paired interquartile intervals below cross zero for lookup memory inlining alone, both restrict tests and mask flag pruning. Treat those effects as unresolved. Mask already has dead intermediate flags masked off. The diagnostic flag variant preserves complete result flags on exit. The direct-entry diagnostic also permits compiler inlining across the call and measures that combined effect. No diagnostic caller, kernel variant or alternate flags enter the gate measurement.

```sh
mkdir -p .bench/4b2
python3 measure/full/ceiling.py opt1 | tee .bench/4b2/corrected.log
setsid --fork --wait prlimit --as=3221225472 driver-wasm-port/.venv/bin/python measure/full/isolate.py lookup mask >.bench/4b2/diag.log 2>&1
taskset -c 3 python3 measure/full/isolate_run.py | tee .bench/4b2/isolate.log
PYTHONPATH=.bench/deps:.bench/mit/tools:measure/path:measure/cpu X87PC=1 driver-wasm-port/.venv/bin/python measure/full/compare.py all2 | tee .bench/4b2/compare.log
```

Raw output follows. Page relocation counts for entire pages include neighboring code. The per-case C counts below cover only the selected instructions. See local `.bench/4b2` for the C cases, expanded operations, disassemblies, generated diagnostic source and individual timings.

```text
fixture SHA256 428cb244c73ffc43cb4b64d67e098abce501b93e8320f4a790b93a433c66d3a0
slowest lookup ratio 14.95415021102768 every ratio <= 5.73 False ceiling 4.360659 projected ms 65.20994970506975 limit 25 FAIL
root 0040b1c0 regenerated identical C ad9c9bc9e8f446e319d9f6c97d89515f157118f40bf3b013ebd8ff53f49a130e
vector 00408f70 regenerated identical C 6153efe18f536d5ca6a7781cac8c35439b7c5f8dc75ac56d39d5448896d5c9d7
matrix 0040a5d0 regenerated identical C 692f2418e446d2bbcfa1c3c61c4b65b22fb571dad1032e15eea0c28b119f8de5
mask 004085d0 regenerated identical C 8224b77a1c19e641e0d22f474e1e5a3ac223ba34474ea5539c46139ecd97f8e4
lookup 00baee00 regenerated identical C 9c70030ebe4ded7a18cedcfe8020aa4466d79089778b78d2901ce41ff3f8cb9d
scatter 00bc6ec0 regenerated identical C 5cad58bb66ce8e94875af7537544f4640c9109eb2313d0b029f3521ce86281bc
lookup Stage 2 Wasm run arm c3c e53 {'call': 0, 'call_indirect': 0, 'br_table': 0, 'local.set': 2, 'local.tee': 15, 'i32.load': 15, 'i32.store': 24}
C flag masks lookup ['0x04u', '0x04u', '0x04u', '0x04u', '0x0cu', '0x0cu', '0x0cu', '0x0cu', '0x3fu', '0x3fu'] identical to full True
lookup full Wasm page object helper relocations cover 24 C operation sites
mask Stage 2 Wasm run arm e56 110e {'call': 0, 'call_indirect': 0, 'br_table': 0, 'local.set': 10, 'local.tee': 20, 'i32.load': 27, 'i32.store': 34}
C flag masks mask ['0x00u', '0x00u', '0x00u', '0x00u', '0x00u', '0x00u', '0x00u', '0x00u', '0x00u', '0x00u', '0x00u', '0x00u', '0x00u', '0x3fu'] identical to full True
mask full Wasm page object helper relocations cover 54 C operation sites
lookup instructions 30 pages 1 static op calls 24 memory/stack 12 tail 4 popret 2 probe 0
mask instructions 55 pages 2 static op calls 54 memory/stack 36 tail 0 popret 1 probe 0
page 31454 br_table 1 relocated calls 94
page 117 br_table 1 relocated calls 75
page 118 br_table 1 relocated calls 77
driver-sf-web/boxedwine/runtime/emsdk/upstream/bin/clang --target=wasm32-unknown-emscripten --sysroot=driver-sf-web/boxedwine/runtime/emsdk/upstream/emscripten/cache/sysroot -pthread -matomics -mbulk-memory -msimd128 -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full -I.bench/4b/opt1 -O2 -DFULL_IMAGE -Imeasure/cpu -I.bench/4b/opt1/bench -c .bench/4b2/diag.c -o .bench/4b2/diag.o
Google Chrome 159.0.8154.112 {3}
verified every fixture, elapsed ns per 1048576 calls {"lookup":[[44855000,53315000,44530000,23465000,23960000,19100000,15425000,8155000,15685000],[41250000,41910000,38890000,21395000,21525000,17615000,17300000,7340000,13940000],[67005000,43910000,32180000,27115000,23910000,34250000,18910000,9410000,22780000],[41530000,48605000,32075000,21835000,21815000,17175000,14185000,7235000,13810000],[40725000,41170000,32210000,21420000,23250000,20485000,13850000,6925000,13780000],[41535000,44735000,33720000,27180000,21680000,17715000,13555000,7615000,14185000],[40325000,41335000,31870000,21845000,21690000,17805000,13345000,6835000,14565000],[40645000,43600000,31920000,21830000,22365000,17090000,13265000,7150000,13820000],[41155000,45795000,31800000,21720000,21315000,17375000,13210000,7175000,13950000],[48945000,45910000,39470000,29145000,26520000,22490000,15825000,7930000,16425000],[67715000,56525000,35980000,22750000,23380000,21915000,14965000,7390000,15275000],[47145000,41895000,32890000,23055000,24325000,19020000,14390000,7360000,15255000],[46285000,43855000,34900000,28320000,26645000,21575000,14980000,8370000,15400000],[78465000,72795000,42605000,29125000,24235000,19415000,14965000,8770000,20525000],[43040000,40730000,31700000,22490000,23040000,19005000,15080000,8240000,16480000]],"mask":[[66495000,61310000,68680000,37035000,40900000,38560000,30500000,17150000,28960000],[77125000,56055000,62425000,34105000,34925000,34435000,27335000,16670000,29550000],[66390000,60010000,53100000,35745000,34585000,34940000,31255000,18450000,36255000],[73205000,64535000,59060000,36390000,35130000,35145000,28355000,17260000,25740000],[70845000,63870000,51120000,34785000,39115000,39850000,27185000,17385000,25670000],[62985000,62465000,49320000,40360000,37650000,41050000,26780000,26650000,40555000],[75795000,73350000,62415000,48840000,45595000,44005000,35390000,28290000,39560000],[72055000,72470000,60375000,48325000,49765000,54165000,58240000,32195000,35055000],[79340000,80935000,53645000,39700000,37285000,36740000,32820000,16940000,29300000],[69680000,57080000,52285000,44930000,41495000,38170000,27255000,16755000,27110000],[61535000,61145000,52735000,40540000,43570000,45325000,27405000,16970000,25375000],[88415000,74935000,61745000,39260000,49410000,41715000,38705000,28375000,39335000],[78375000,66980000,56935000,42065000,42530000,42165000,33270000,21475000,32365000],[74110000,58685000,48090000,35710000,37975000,45180000,27625000,20970000,31290000],[70880000,62760000,70320000,62955000,43395000,48290000,37120000,23890000,32635000]]}
lookup median ns/call, saved vs preceding step, paired median saving [quartiles]
original image 41.0461
memory and stack inline 41.8758 -0.8297 [-3.0518, -0.4244, 5.0068]
other operations inline 31.3663 10.5095 [8.5402, 9.0265, 13.3467]
local CFG 21.6961 9.6703 [8.7833, 9.6226, 12.6171]
restrict context 22.1729 -0.4768 [-0.5245, 0.0191, 2.5034]
dead flags 18.1389 4.034 [3.705, 3.8433, 4.6349]
inline RET 14.2717 3.8671 [3.6478, 4.2439, 6.3276]
direct entry 7.0477 7.2241 [5.908, 6.6042, 7.2241]
explicit locals vs restrict 14.5483 7.6246 [6.7949, 7.6342, 8.6498]
mask median ns/call, saved vs preceding step, paired median saving [quartiles]
original image 68.717
memory and stack inline 59.8526 8.8644 [0.4959, 6.6519, 12.0163]
other operations inline 54.2974 5.5552 [4.5729, 9.5797, 12.1593]
local CFG 37.8609 16.4366 [11.4918, 13.299, 21.4434]
restrict context 39.0053 -1.1444 [-2.8896, -0.4435, 2.5845]
dead flags 39.1483 -0.1431 [-3.2425, -0.0143, 1.5163]
inline RET 29.0871 10.0613 [3.7384, 8.2159, 12.0783]
direct entry 17.5953 11.4918 [9.346, 10.1709, 12.6171]
explicit locals vs restrict 29.8405 9.1648 [5.7554, 9.6083, 12.8222]
```

### 4b.2 repair round 1 — generator only

The generator now emits a second entry path for bounded bodies whose blocks have a single owner, complete internal branch targets and known fallthroughs. The size and span limits are each 512 guest bytes. The same rule applies across the image without a list of hot addresses. It expands the shared C operations with their actual operands, keeps integer registers and arithmetic flags in locals, uses labels within the body and inlines return cleanup. It preserves volatile guest accesses and the existing liveness masks. This introduces no new restrict or alignment assumptions.

The original switch remains for interior entries and ineligible bodies, including explicit trap sites and atomics. Calls still go through invoke. The caller saves its registers and flags before resolving the callee, reloads them only after a normal return and propagates an unwind without writing back stale locals. The fallback preserves explicit trap logging. Guest hardware faults on arbitrary memory accesses remain outside these tests.

The source audit checks each entry guard and the save and reload sequences. A separate probe links the same objects with an instrumented callee for a machine-derived push / call / ret sequence. It checks normal return and unwind propagation with stack, register and flag mutations. A second machine-derived routine makes forward overlapping copies at four byte alignments. Each load must see the previous store. Neither probe is linked into the timed benchmark. These are tests of the generated call boundary and memory semantics. No game exception handlers were bound.

A session interruption left 222 completed native objects. The same round resumed using the build script's source timestamps. The recorded build time and sampled peak cover the resumed portion only. No timing estimate for the missing portion is used. The test link checks the complete object list, flags and digests. All six kernels use the regular image entry and the unchanged Stage 2 fixtures. The original comparison uses the preserved Stage 2 machine-code binary with its guest section checked against the PE.

```sh
d=.bench/4b/r1
setsid --fork --wait prlimit --as=3221225472 bash measure/full/all.sh r1
# Resume after interruption only
setsid --fork --wait prlimit --as=3221225472 python3 measure/full/memory.py "$d/memory" bash measure/full/build.sh r1
driver-wasm-port/.venv/bin/python measure/full/boundary.py r1 audit
setsid --fork --wait prlimit --as=3221225472 driver-wasm-port/.venv/bin/python measure/full/benchmark.py r1
setsid --fork --wait prlimit --as=3221225472 driver-wasm-port/.venv/bin/python measure/full/boundary.py r1 build
driver-wasm-port/.venv/bin/python measure/full/audit.py r1
setsid --fork --wait prlimit --as=3221225472 python3 measure/full/check_opt.py r1
bash measure/full/check_boundary.sh r1
python3 measure/full/run.py r1
taskset -c 3 python3 -u measure/cpu/trial.py "$d/bench"
python3 measure/full/ceiling.py r1
```

**Round 1 FAIL.** Matrix sets the ceiling at 37.0863 ms. Vector and lookup also exceed the ratio target. All snapshots matched. The Wasm binary grew to 106,293,925 bytes with the alternate-entry fallback retained.

| Case | PC | Original ns | Native ns | Wasm ns | Wasm / original | Ceiling ms |
|---|---|---:|---:|---:|---:|---:|
| root | 0040b1c0 | 13.4156 | 26.3561 | 27.6899 | 2.064010 | 9.0004 |
| vector | 00408f70 | 11.3992 | 43.2608 | 74.5869 | 6.543164 | 28.5325 |
| matrix | 0040a5d0 | 40.4984 | 203.4570 | 344.4290 | 8.504756 | 37.0863 |
| mask | 004085d0 | 6.9627 | 19.9483 | 28.2240 | 4.053583 | 17.6763 |
| lookup | 00baee00 | 2.9304 | 14.0984 | 20.9141 | 7.137048 | 31.1222 |
| scatter | 00bc6ec0 | 15.9731 | 43.0597 | 63.3764 | 3.967686 | 17.3017 |

```text
elapsed=28.80 peak_KiB=230988
fused {'instructions': 1657904, 'calls': 125831, 'returns': 65978, 'fault/atomic': 109, 'external jump': 2614, 'entries': 52841, 'span': 284, 'ownership': 1176, 'external continuation': 93, 'opaque CPU access': 154, 'opaque': 1}
elapsed=13.62 peak_KiB=126996
native compile units 552 seconds 147.059920336
native link seconds 2.8295163839999873 bytes 154866204
wasm compile units 552 seconds 195.65327251600002
wasm link seconds 0.7699151989999677 bytes 106293925
elapsed=346.36 peak_KiB=564848
tree peak KiB 726116
alias probe mov eax,[esp+4] mov edx,[eax] mov [ecx+98h],edx mov edx,[eax+4] mov [ecx+9Ch],edx mov edx,[eax+8] mov [ecx+0A0h],edx mov eax,[eax+0Ch] mov [ecx+0A4h],eax ret 4
derived boundary probe {'CALL_SITE': 4281152, 'DESTINATION': 4279456, 'RESUME': 4281159, 'ARGUMENT': 0, 'COPY_SITE': 4284912, 'MEMBER': 152}
entry guards 52841 synchronized calls 125831 synchronized returns 65978
root 0040b1c0 unit code0001.c
vector 00408f70 unit code0001.c
matrix 0040a5d0 unit code0001.c
mask 004085d0 unit code0001.c
lookup 00baee00 unit code0314.c
scatter 00bc6ec0 unit code0318.c
i686 synchronized return, unwind and four overlap alignments passed
Wasm synchronized return, unwind and four overlap alignments passed 6
roots with switch arm 61644 of 61644
switch arms 2893806 largest region arms 125 verified sites {'calls': 18719, 'jumps': 1560, 'traps': 204}
trap classes {'cpuid': 22, 'int3': 2, 'fnclex': 3, 'stmxcsr': 27, 'wait': 60, 'fnsave': 2, 'frstor': 2, 'repz ret': 1, 'ldmxcsr': 8, 'int': 16, 'fnstenv': 2, 'fldenv': 2, 'psubq': 1, 'unpcklpd': 17, 'shufpd': 3, 'emms': 8, 'rdtsc': 3, 'hlt': 1, 'mov': 1, 'pop': 1, 'pmuludq': 22}
native objects 552 warnings 0
wasm objects 552 warnings 0
native startup through tests and exit ms 3.5618250000197804 peak KiB 20840 probe=1 unwind=321
native negative 0 -4 trap source=0040810c target=00000000 reason=1
native negative 1 -4 trap source=0040810c target=00401002 reason=1
native negative 2 -4 trap source=004b586a target=004b586a reason=2
native negative 3 -4 trap source=00401054 target=00404e30 reason=3
Google Chrome 159.0.8154.112
Chrome process tree sampled peak RSS KiB 1613932
{"bytes":106293925,"isolated":true,"shared":134217728,"fetch_ms":155.49499999999534,"compile_ms":208.95000000001164,"instantiate_ms":5.5499999999883585,"startup_ms":370.76500000001397,"unwind":321,"probe":1,"traps":[[4227340,0,1],[4227340,4198402,1],[4937834,4937834,2],[4198484,4214320,3]]}
entries.h 61a14080ca076f61cf7b4a25bd87df2ab7695a3f2ca4e9c26bddee4d1df358e9
scores.json 283ef68c5c3cd0319e896906dcec2a40200463758aa7688aed648f9fefade70e
original 82d527c391b196ffdb43439ab3af108c3fc0e954824b42a4e9af413611847188
original .guest matches PE .text 9c9bb34d2d4fceeed015e99d196e1e5426d9a5019684f663aead4dccf371d798
native image objects reused 552 manifest baf1d2faa8910dc7e8a353d90fd4b4901c65a8ab9971572877dc29974ac8af6e
clang -m32 -march=i686 -msse2 -mfpmath=sse -fno-pie -isystem .bench/4b/sys/usr/include -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full -I.bench/4b/r1 -O2 -DFULL_IMAGE -I.bench/4b/r1/bench -c measure/cpu/bench.c -o .bench/4b/r1/bench/native.o
.bench/4b/r1/bench/native bytes 155349772 sha256 c29422f0eff075cdbcdab9e57d23edcd8820d273fdb71a69194b3c443ac5e325
wasm image objects reused 552 manifest 9b7117d38fe89efe83e49c9b059091c59e354e3fd6ee9411cb5de91059f24304
driver-sf-web/boxedwine/runtime/emsdk/upstream/bin/clang --target=wasm32-unknown-emscripten --sysroot=driver-sf-web/boxedwine/runtime/emsdk/upstream/emscripten/cache/sysroot -pthread -matomics -mbulk-memory -msimd128 -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full -I.bench/4b/r1 -O2 -DFULL_IMAGE -I.bench/4b/r1/bench -c measure/cpu/bench.c -o .bench/4b/r1/bench/wasm.o
.bench/4b/r1/bench/bench.wasm bytes 106295628 sha256 b8cad8a61c4978ed657d259d116afb56d932242d3fd8e988c7fbfa4d92a581d2
emitted masks checked 427761 zero 117713 partial 109279 all 200769 call barriers 206100 trap manifest unchanged
native 552 objects -O2 checked, poll helper ops0000.c op229
  %9 = load volatile i32, ptr %8, align 1
  br i1 %10, label %4, label %11, !llvm.loop !4
wasm 552 objects -O2 checked, poll helper ops0000.c op229
  %6 = load volatile i32, ptr %4, align 1
  br i1 %7, label %5, label %8, !llvm.loop !2
Google Chrome 159.0.8154.112 {'cases': 6, 'rounds': 9}
affinity {3}
all fixtures byte-identical 471248 bytes each, SHA256 of initial + outputs 428cb244c73ffc43cb4b64d67e098abce501b93e8320f4a790b93a433c66d3a0
ns per 1048576 calls {'original': [[14675085, 12323073, 43231570, 6935719, 2865156, 17029070], [14067277, 11342367, 40498048, 7597087, 3913265, 14368456], [12992278, 11938795, 39768067, 7300949, 2860683, 16997018], [13657690, 11952932, 45130690, 8225887, 3454624, 16577937], [14749580, 12383833, 43192116, 7196088, 2993261, 18359416], [13736438, 10530085, 41648812, 7461735, 3804760, 17318318], [14771502, 11355924, 41739620, 7566926, 3310043, 16188229], [13374658, 11964738, 42910225, 6632504, 2924616, 15902111], [14121971, 13195485, 42465652, 6418028, 3072699, 16749056]], 'native': [[25829206, 44016774, 206204815, 18811666, 13245334, 46187867], [27636383, 48809018, 226076071, 23030372, 14792046, 46994409], [27786341, 52153889, 208231944, 22051714, 14975779, 48104990], [27886407, 46728842, 220185999, 20850344, 14783277, 45151377], [28854150, 47650643, 213499892, 23436447, 14767709, 45850168], [26669308, 43792246, 214763212, 21958736, 15200756, 42285046], [25911252, 44550831, 213340110, 20886416, 14603648, 40093597], [26276153, 44031188, 203581811, 19059516, 13026814, 42438591], [31698310, 45362221, 206246885, 20917270, 16628834, 43700340]], 'wasm': [[28270000, 95525000, 370765000, 29200000, 22010000, 67695000], [30940000, 77105000, 359130000, 31345000, 21985000, 61485000], [31275000, 75335000, 345900000, 29595000, 21205000, 66660000], [29035000, 78210000, 371275000, 31355000, 22330000, 69730000], [32905000, 86835000, 348415000, 27900000, 20030000, 64980000], [27840000, 73380000, 345860000, 30740000, 20880000, 60630000], [28790000, 74075000, 361160000, 31075000, 21930000, 65410000], [27995000, 79975000, 363525000, 28065000, 23015000, 66885000], [31870000, 80690000, 361170000, 27990000, 21705000, 66455000]]}
slowest matrix ratio 8.504755796519973 every ratio <= 5.73 False ceiling 4.360659 projected ms 37.08633990689699 limit 25 FAIL
```

### 4b.2 repair round 2 — final permitted round

The generator keeps the same entry set as round 1. It moves the fallback switch to a separate function and represents byte parity using compiler parity. For eligible functions without calls, XMM values including upper lanes stay in typed locals until return. Only the thread context in these leaf functions is restricted. This relies on valid guest addresses being separate from the host Thread allocation. Guest input, output and stack buffers can overlap each other. Calls, atomics and explicit faults never cross a live XMM cache.

Eligible direct calls to a leaf in the same translation unit check its region binding and call its generated body. They push the same return address, check the returned PC and propagate unwind status. Redirects and indirect calls keep using invoke. The boundary test now selects an actual locally bound caller and overrides the callee's region in a separate test instance. It checks that the override takes effect for both return and unwind. The gate uses the unchanged 4b.1 harness and runtime, all image objects and the six original fixtures. No dispatch override or diagnostic path is used there.

```sh
d=.bench/4b/r2
setsid --fork --wait prlimit --as=3221225472 bash measure/full/all.sh r2
cmp .bench/4b/{r1,r2}/fused.tsv
driver-wasm-port/.venv/bin/python measure/full/boundary.py r2 audit
setsid --fork --wait prlimit --as=3221225472 driver-wasm-port/.venv/bin/python measure/full/benchmark.py r2
setsid --fork --wait prlimit --as=3221225472 driver-wasm-port/.venv/bin/python measure/full/boundary.py r2 build
driver-wasm-port/.venv/bin/python measure/full/audit.py r2
setsid --fork --wait prlimit --as=3221225472 python3 measure/full/check_opt.py r2
bash measure/full/check_boundary.sh r2
python3 measure/full/run.py r2
taskset -c 3 python3 -u measure/cpu/trial.py "$d/bench"
python3 measure/full/ceiling.py r2
```

**4b.2 PASS on the second and final repair. Stop here.** Lookup was slowest. Its median Wasm / original ratio of 5.463407 gives 23.8241 ms at the requested 4.360659 ms ceiling. All six ratios were below 5.73. Both targets matched the original and prior Stage 2 fixture snapshots. Both passed the redirected call, unwind propagation, overlapping memory and explicit trap tests.

This pass is a CPU projection from the six fixtures. Lookup has limited margin and its original baseline varied between runs. From round 1 to round 2, lookup's Wasm median decreased from 20.9141 to 18.6205 ns while its original median increased from 2.9304 to 3.4082 ns. Both affected the ratio. Mask's Wasm median increased from 28.2240 to 31.1327 ns. The final Wasm image is larger than the 4b.1 image because it retains both execution paths. No whole-game correctness or driving performance claim follows. 4b.1 remains failed. Items 3 and 4 and Stage 4c have not started.

| Case | PC | Original ns | Native ns | Wasm ns | Wasm / original | Ceiling ms |
|---|---|---:|---:|---:|---:|---:|
| root | 0040b1c0 | 12.9640 | 27.2555 | 22.5782 | 1.741617 | 7.5946 |
| vector | 00408f70 | 11.6358 | 27.6461 | 39.0291 | 3.354229 | 14.6266 |
| matrix | 0040a5d0 | 39.1107 | 116.8681 | 137.3768 | 3.512508 | 15.3168 |
| mask | 004085d0 | 7.2152 | 21.4142 | 31.1327 | 4.314882 | 18.8157 |
| lookup | 00baee00 | 3.4082 | 13.9826 | 18.6205 | 5.463407 | 23.8241 |
| scatter | 00bc6ec0 | 16.1389 | 42.8824 | 56.2954 | 3.488174 | 15.2107 |

```text
elapsed=26.66 peak_KiB=231080
fused {'instructions': 1657904, 'calls': 125831, 'returns': 65978, 'xmm locals': 14813, 'fault/atomic': 109, 'external jump': 2614, 'direct leaf calls': 3998, 'entries': 52841, 'span': 284, 'ownership': 1176, 'external continuation': 93, 'opaque CPU access': 154, 'opaque': 1}
elapsed=14.60 peak_KiB=128048
native compile units 552 seconds 288.7612933490001
native link seconds 1.9287828020000006 bytes 149758268
wasm compile units 552 seconds 189.49982773299996
wasm link seconds 0.72189328200011 bytes 104327074
elapsed=480.96 peak_KiB=578516
tree peak KiB 735500
probe redirects a locally bound call True
alias probe mov eax,[esp+4] mov edx,[eax] mov [ecx+98h],edx mov edx,[eax+4] mov [ecx+9Ch],edx mov edx,[eax+8] mov [ecx+0A0h],edx mov eax,[eax+0Ch] mov [ecx+0A4h],eax ret 4
derived boundary probe {'CALL_SITE': 8623232, 'DESTINATION': 8614176, 'RESUME': 8623239, 'ARGUMENT': 0, 'COPY_SITE': 4284912, 'MEMBER': 152}
entry guards 52841 synchronized calls 125831 synchronized returns 65978 locally bound 3998
root 0040b1c0 unit code0001.c
vector 00408f70 unit code0001.c
matrix 0040a5d0 unit code0001.c
mask 004085d0 unit code0001.c
lookup 00baee00 unit code0314.c
scatter 00bc6ec0 unit code0318.c
i686 synchronized return, unwind and four overlap alignments passed
Wasm synchronized return, unwind and four overlap alignments passed 6
roots with switch arm 61644 of 61644
switch arms 2893806 largest region arms 125 verified sites {'calls': 18719, 'jumps': 1560, 'traps': 204}
trap classes {'cpuid': 22, 'int3': 2, 'fnclex': 3, 'stmxcsr': 27, 'wait': 60, 'fnsave': 2, 'frstor': 2, 'repz ret': 1, 'ldmxcsr': 8, 'int': 16, 'fnstenv': 2, 'fldenv': 2, 'psubq': 1, 'unpcklpd': 17, 'shufpd': 3, 'emms': 8, 'rdtsc': 3, 'hlt': 1, 'mov': 1, 'pop': 1, 'pmuludq': 22}
native objects 552 warnings 0
wasm objects 552 warnings 0
native startup through tests and exit ms 3.7785550000535295 peak KiB 20832 probe=1 unwind=321
native negative 0 -4 trap source=0040810c target=00000000 reason=1
native negative 1 -4 trap source=0040810c target=00401002 reason=1
native negative 2 -4 trap source=004b586a target=004b586a reason=2
native negative 3 -4 trap source=00401054 target=00404e30 reason=3
Google Chrome 159.0.8154.112
Chrome process tree sampled peak RSS KiB 1588256
{"bytes":104327074,"isolated":true,"shared":134217728,"fetch_ms":122.52499999990687,"compile_ms":192.54000000003725,"instantiate_ms":4.614999999990687,"startup_ms":320.38999999989755,"unwind":321,"probe":1,"traps":[[4227340,0,1],[4227340,4198402,1],[4937834,4937834,2],[4198484,4214320,3]]}
entries.h 61a14080ca076f61cf7b4a25bd87df2ab7695a3f2ca4e9c26bddee4d1df358e9
scores.json 283ef68c5c3cd0319e896906dcec2a40200463758aa7688aed648f9fefade70e
original 82d527c391b196ffdb43439ab3af108c3fc0e954824b42a4e9af413611847188
original .guest matches PE .text 9c9bb34d2d4fceeed015e99d196e1e5426d9a5019684f663aead4dccf371d798
native image objects reused 552 manifest 7cd0cda654e89733dbd327ccc2f1bbadb52bdb6b48ed8b8c022500a9c36617a2
clang -m32 -march=i686 -msse2 -mfpmath=sse -fno-pie -isystem .bench/4b/sys/usr/include -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full -I.bench/4b/r2 -O2 -DFULL_IMAGE -I.bench/4b/r2/bench -c measure/cpu/bench.c -o .bench/4b/r2/bench/native.o
.bench/4b/r2/bench/native bytes 150233644 sha256 72c575351ed4c80557440c1d8ed9549f3680c41bbe5b24898c14aeca43b4b890
wasm image objects reused 552 manifest f15a8b0e56a09b67423b09407cc9068b0f5d837bef3a6774d7e506e33d7e5387
driver-sf-web/boxedwine/runtime/emsdk/upstream/bin/clang --target=wasm32-unknown-emscripten --sysroot=driver-sf-web/boxedwine/runtime/emsdk/upstream/emscripten/cache/sysroot -pthread -matomics -mbulk-memory -msimd128 -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full -I.bench/4b/r2 -O2 -DFULL_IMAGE -I.bench/4b/r2/bench -c measure/cpu/bench.c -o .bench/4b/r2/bench/wasm.o
.bench/4b/r2/bench/bench.wasm bytes 104328777 sha256 21be735b22c14703c459e5c18e92c52857fd3feac4aaff9aa8b37b0d1d6ccbec
emitted masks checked 427761 zero 117713 partial 109279 all 200769 call barriers 206100 trap manifest unchanged
native 552 objects -O2 checked, poll helper ops0000.c op229
  %9 = load volatile i32, ptr %8, align 1
  br i1 %10, label %4, label %11, !llvm.loop !4
wasm 552 objects -O2 checked, poll helper ops0000.c op229
  %6 = load volatile i32, ptr %4, align 1
  br i1 %7, label %5, label %8, !llvm.loop !2
Google Chrome 159.0.8154.112 {'cases': 6, 'rounds': 9}
affinity {3}
all fixtures byte-identical 471248 bytes each, SHA256 of initial + outputs 428cb244c73ffc43cb4b64d67e098abce501b93e8320f4a790b93a433c66d3a0
ns per 1048576 calls {'original': [[12512479, 12190353, 39001626, 7325188, 3251653, 15036251], [13312040, 11138780, 40574956, 7367070, 3229618, 15502622], [12493462, 12201016, 61536385, 15657602, 9155334, 33758341], [15125742, 12553137, 41010587, 7814105, 3573777, 17094806], [14775019, 10205763, 45063849, 7328843, 3961043, 17368058], [14849868, 12467133, 45665122, 7191618, 3882433, 16922893], [13384184, 10720722, 43426685, 7565677, 3319597, 18233473], [13593689, 12207347, 39751796, 7941680, 3188492, 16636099], [14805330, 12293493, 39572947, 7846392, 3704396, 14803514]], 'native': [[26150152, 26212986, 118527081, 20009378, 13887259, 44513280], [26190534, 30637056, 119367129, 22652487, 15042007, 43240503], [64307239, 71818025, 226633406, 24034135, 16878650, 46771161], [28300777, 28623196, 132968977, 21173412, 14856675, 44965503], [30468898, 30802090, 123370833, 21824208, 14550840, 67775869], [28579489, 29519189, 126145080, 22786547, 14661794, 47018454], [29621167, 27831722, 120237642, 23556395, 15350427, 46969717], [28624802, 28989063, 114523719, 19858571, 14203175, 42473585], [27332890, 25294989, 122545115, 22454454, 12888830, 43622656]], 'wasm': [[24275000, 40925000, 144355000, 38235000, 23355000, 93880000], [22375000, 43595000, 139680000, 32420000, 18355000, 54655000], [21195000, 38475000, 133435000, 30695000, 18245000, 56480000], [23675000, 44410000, 146195000, 32640000, 20235000, 59440000], [25085000, 41435000, 144050000, 32910000, 20355000, 58435000], [20975000, 38895000, 134940000, 30720000, 19525000, 56460000], [22090000, 37985000, 152055000, 34675000, 19160000, 59030000], [24240000, 42160000, 147190000, 32645000, 18890000, 60275000], [24020000, 40100000, 142840000, 34395000, 20285000, 60735000]]}
slowest lookup ratio 5.463407481776283 every ratio <= 5.73 True ceiling 4.360659 projected ms 23.824057006075083 limit 25 PASS
```

## 4b.2 repeat gate A — MARGINAL, stop before B

All three scheduled repeats exceeded 25 ms on lookup alone. The original round 2 result stands as an individual pass. Its conditional acceptance did not hold across fresh Chrome processes. No tuning, extra trials, rebuilding or relinking. Items B, C and D have not started.

The original, native and Wasm executables and both sets of 552 objects matched the recorded round 2 hashes before and after the three trials. Each invocation of trial.py used a new Chrome process and temporary profile. The nine timing rounds per trial, 1,048,576 calls per batch, kernels and warmups were unchanged. The gate multiplies 4.360659 ms by the largest ratio of median Wasm to median original times in each trial. All snapshots were byte-identical to Stage 2.

Lookup projected to 26.0185, 26.1002 and 25.7020 ms. Its original median was 2.7434–2.7715 ns versus 3.4082 ns in the prior pass. Wasm also ran faster at 16.1695–16.5367 ns versus 18.6205 ns, with a smaller proportional improvement. The ratio therefore rose on every repeat.

The benchmark stayed pinned to CPU 3 with its performance governor. The separate monitor ran on CPU 0 and sampled CPU 3 frequency, process phase, host utilization, CPU 3 utilization, its sibling CPU 7 and load average about every 50 ms. Chrome phase medians stayed near 4.13 GHz. Original phase medians ranged from 4.14 to 4.20 GHz. There were brief lower frequency readings, especially during Chrome in trials 2 and 3. Host utilization including the benchmark was 13.74–15.02 percent and sibling utilization was 2.19–3.34 percent. The sample windows include startup and warmup. They cannot attribute a particular timing to a frequency excursion or competing work. No corrections were applied.

### Reproduction and evidence

The runner reserves a new results directory and refuses to overwrite a prior set. The three raw sample streams are under `.bench/4b/r2/repeat/{1,2,3}/bench/samples.csv` alongside the raw timings, fixture bytes and projection outputs. The verify command only checks existing files. The measurement command below was run once.

```sh
python3 measure/full/repeat.py verify
set -o pipefail
taskset -c 0 python3 -u measure/full/repeat.py | tee .bench/4b/r2/repeats.log
```

```text
verified native image objects reused 552 manifest 7cd0cda654e89733dbd327ccc2f1bbadb52bdb6b48ed8b8c022500a9c36617a2
verified wasm image objects reused 552 manifest f15a8b0e56a09b67423b09407cc9068b0f5d837bef3a6774d7e506e33d7e5387
verified original 82d527c391b196ffdb43439ab3af108c3fc0e954824b42a4e9af413611847188
verified native 72c575351ed4c80557440c1d8ed9549f3680c41bbe5b24898c14aeca43b4b890
verified bench.wasm 21be735b22c14703c459e5c18e92c52857fd3feac4aaff9aa8b37b0d1d6ccbec
verified scores.json 283ef68c5c3cd0319e896906dcec2a40200463758aa7688aed648f9fefade70e
CPU3 siblings [3, 7] governor performance
run 1 UTC 2026-12-27 06:05:57
Google Chrome 159.0.8154.112 {'cases': 6, 'rounds': 9}
affinity {3}
all fixtures byte-identical 471248 bytes each, SHA256 of initial + outputs 428cb244c73ffc43cb4b64d67e098abce501b93e8320f4a790b93a433c66d3a0
host busy pct 15.02
CPU3 busy pct 94.34
sibling busy pct 2.94
load1 start/end 0.50 0.73
chrome first pid 13735 samples 90 CPU3 kHz min median max 3792371 4126806.5 4200042
native first pid 13966 samples 42 CPU3 kHz min median max 3800000 4144136.0 4200042
original first pid 13965 samples 16 CPU3 kHz min median max 3959057 4174628.5 4200042
fixture SHA256 428cb244c73ffc43cb4b64d67e098abce501b93e8320f4a790b93a433c66d3a0
| Case | PC | Original ns | Native ns | Wasm ns | Wasm / original | Ceiling ms |
|---|---|---:|---:|---:|---:|---:|
| root | 0040b1c0 | 11.4342 | 22.5854 | 18.3487 | 1.604719 | 6.9976 |
| vector | 00408f70 | 9.7694 | 23.0350 | 33.4311 | 3.422013 | 14.9222 |
| matrix | 0040a5d0 | 34.1084 | 99.5869 | 115.6235 | 3.389886 | 14.7821 |
| mask | 004085d0 | 5.6976 | 17.9066 | 26.8841 | 4.718462 | 20.5756 |
| lookup | 00baee00 | 2.7715 | 11.8050 | 16.5367 | 5.966638 | 26.0185 |
| scatter | 00bc6ec0 | 13.5052 | 36.1418 | 48.2559 | 3.573133 | 15.5812 |
slowest lookup ratio 5.966638439259517 every ratio <= 5.73 False ceiling 4.360659 projected ms 26.018475609902968 limit 25 FAIL

run 2 UTC 2026-12-27 06:06:05
Google Chrome 159.0.8154.112 {'cases': 6, 'rounds': 9}
affinity {3}
all fixtures byte-identical 471248 bytes each, SHA256 of initial + outputs 428cb244c73ffc43cb4b64d67e098abce501b93e8320f4a790b93a433c66d3a0
host busy pct 13.76
CPU3 busy pct 94.47
sibling busy pct 3.34
load1 start/end 0.73 0.75
chrome first pid 13985 samples 89 CPU3 kHz min median max 2555658 4128983 4200042
native first pid 14206 samples 44 CPU3 kHz min median max 3800000 4160912.0 4200042
original first pid 14205 samples 16 CPU3 kHz min median max 3799882 4139884.5 4200042
fixture SHA256 428cb244c73ffc43cb4b64d67e098abce501b93e8320f4a790b93a433c66d3a0
| Case | PC | Original ns | Native ns | Wasm ns | Wasm / original | Ceiling ms |
|---|---|---:|---:|---:|---:|---:|
| root | 0040b1c0 | 11.4212 | 22.8838 | 18.5966 | 1.628262 | 7.1003 |
| vector | 00408f70 | 9.7159 | 23.0674 | 33.0496 | 3.401583 | 14.8331 |
| matrix | 0040a5d0 | 33.9903 | 100.1373 | 115.4375 | 3.396190 | 14.8096 |
| mask | 004085d0 | 5.7094 | 18.0201 | 25.3725 | 4.444022 | 19.3789 |
| lookup | 00baee00 | 2.7621 | 11.7932 | 16.5319 | 5.985388 | 26.1002 |
| scatter | 00bc6ec0 | 13.5329 | 36.4262 | 48.1319 | 3.556673 | 15.5094 |
slowest lookup ratio 5.985387850370483 every ratio <= 5.73 False ceiling 4.360659 projected ms 26.1002353982087 limit 25 FAIL

run 3 UTC 2026-12-27 06:06:13
Google Chrome 159.0.8154.112 {'cases': 6, 'rounds': 9}
affinity {3}
all fixtures byte-identical 471248 bytes each, SHA256 of initial + outputs 428cb244c73ffc43cb4b64d67e098abce501b93e8320f4a790b93a433c66d3a0
host busy pct 13.74
CPU3 busy pct 94.43
sibling busy pct 2.19
load1 start/end 0.75 1.08
chrome first pid 14225 samples 89 CPU3 kHz min median max 3102612 4129714 4200042
native first pid 14452 samples 42 CPU3 kHz min median max 3800000 4176288.0 4200000
original first pid 14451 samples 16 CPU3 kHz min median max 3800000 4199978.5 4200000
fixture SHA256 428cb244c73ffc43cb4b64d67e098abce501b93e8320f4a790b93a433c66d3a0
| Case | PC | Original ns | Native ns | Wasm ns | Wasm / original | Ceiling ms |
|---|---|---:|---:|---:|---:|---:|
| root | 0040b1c0 | 11.5751 | 22.5396 | 18.3868 | 1.588486 | 6.9268 |
| vector | 00408f70 | 9.9410 | 22.8396 | 32.8588 | 3.305393 | 14.4137 |
| matrix | 0040a5d0 | 34.0365 | 99.2601 | 116.1766 | 3.413299 | 14.8842 |
| mask | 004085d0 | 5.6019 | 17.8287 | 24.7812 | 4.423740 | 19.2904 |
| lookup | 00baee00 | 2.7434 | 11.7320 | 16.1695 | 5.894056 | 25.7020 |
| scatter | 00bc6ec0 | 13.1948 | 35.7784 | 48.4037 | 3.668383 | 15.9966 |
slowest lookup ratio 5.894055781302199 every ratio <= 5.73 False ceiling 4.360659 projected ms 25.701967389237463 limit 25 FAIL

verified native image objects reused 552 manifest 7cd0cda654e89733dbd327ccc2f1bbadb52bdb6b48ed8b8c022500a9c36617a2
verified wasm image objects reused 552 manifest f15a8b0e56a09b67423b09407cc9068b0f5d837bef3a6774d7e506e33d7e5387
verified original 82d527c391b196ffdb43439ab3af108c3fc0e954824b42a4e9af413611847188
verified native 72c575351ed4c80557440c1d8ed9549f3680c41bbe5b24898c14aeca43b4b890
verified bench.wasm 21be735b22c14703c459e5c18e92c52857fd3feac4aaff9aa8b37b0d1d6ccbec
verified scores.json 283ef68c5c3cd0319e896906dcec2a40200463758aa7688aed648f9fefade70e
repeat gate [False, False, False] MARGINAL
Trial 1
ns per 1048576 calls {'original': [[11906297, 10061744, 35242939, 5803593, 2893609, 13596553], [11942964, 9975552, 35991683, 6270512, 2948349, 14320371], [11989635, 9981034, 35154588, 5815591, 3132707, 13658037], [11909577, 10281259, 35301433, 5756958, 2906159, 13691182], [11696765, 10266880, 35194836, 6159470, 2855262, 14939354], [12096906, 10586295, 35765217, 6457289, 2876920, 15403486], [12192139, 10243970, 36289090, 5974404, 3272108, 13993555], [12350891, 10526384, 36040807, 5793117, 3319100, 14161242], [12235693, 10046927, 36719222, 5984229, 2887170, 14183273]], 'native': [[22845320, 23372249, 102858606, 19115810, 12466909, 37854082], [23698619, 24569531, 104463619, 18776417, 12444601, 38439950], [23865605, 24667581, 104424410, 18076144, 11858022, 36522572], [22765912, 23531381, 101518543, 18096180, 12195336, 36255366], [22705653, 24153927, 102087042, 18609668, 11937080, 36546336], [23172014, 23446010, 100973198, 18682285, 12068145, 38048949], [23850498, 23921127, 104479660, 18884662, 12732702, 38541277], [24482471, 24715153, 105509047, 19057151, 12656072, 38565073], [23682462, 24973398, 104431256, 18979480, 12378393, 37897406]], 'wasm': [[19570000, 33635000, 121240000, 28405000, 17505000, 50600000], [19065000, 33720000, 122720000, 28615000, 17340000, 49365000], [19140000, 35285000, 121610000, 27580000, 16735000, 58480000], [20240000, 62310000, 120620000, 27820000, 16805000, 49540000], [18630000, 33545000, 120170000, 27620000, 16930000, 49790000], [18955000, 34400000, 117355000, 27165000, 19155000, 64275000], [30985000, 38555000, 120280000, 28235000, 17415000, 52410000], [19560000, 35380000, 122985000, 28270000, 17580000, 52335000], [19240000, 35055000, 125480000, 28190000, 17065000, 50590000]]}
Trial 2
ns per 1048576 calls {'original': [[11962251, 9961352, 35213607, 5986694, 2837665, 13470284], [11794622, 10056103, 35453357, 6099860, 2994739, 14224096], [11964823, 10353701, 35521502, 6341377, 2896220, 14090211], [11975961, 10306207, 37970985, 5720299, 3008717, 14487516], [12575517, 11086047, 35871074, 6299406, 3075921, 14110804], [11804679, 9863886, 35641408, 5898950, 2843663, 14229667], [12147789, 10187904, 35273607, 6287178, 2877657, 15213026], [12013777, 11300154, 36023539, 5867310, 3155381, 14190228], [12044262, 9961347, 35841972, 5887186, 2852533, 14052885]], 'native': [[22936497, 23330931, 107753575, 18895419, 12711001, 38477902], [23619048, 23460618, 101858673, 18050463, 11819106, 36411635], [24093683, 24187902, 103680574, 18693062, 12366059, 38874610], [23995437, 24785404, 105394302, 22495354, 12541080, 38116421], [23608404, 24123609, 105431861, 18959359, 12560891, 38422169], [24118617, 24328713, 102335507, 18924130, 12593395, 36543058], [22973456, 23358096, 102429579, 18714905, 12251668, 38195680], [24284118, 24871646, 105113785, 18376298, 12226479, 38527997], [25011332, 25890486, 105001546, 19159872, 12097985, 37157033]], 'wasm': [[21360000, 34655000, 124795000, 26785000, 18225000, 50855000], [18650000, 35665000, 122500000, 26865000, 17335000, 51620000], [19690000, 34535000, 135905000, 29775000, 40955000, 52575000], [20175000, 38225000, 123710000, 26605000, 17420000, 50470000], [19145000, 34695000, 120590000, 26470000, 24655000, 53245000], [19680000, 34205000, 121045000, 26380000, 16960000, 50355000], [19500000, 34375000, 119995000, 27550000, 16555000, 49300000], [18590000, 37490000, 120445000, 26500000, 16830000, 49615000], [19255000, 34560000, 120160000, 25640000, 16605000, 49965000]]}
Trial 3
ns per 1048576 calls {'original': [[12075874, 9920431, 35255295, 5830590, 2863512, 13640780], [12178732, 10113229, 35249432, 5999763, 2905025, 13831315], [11685776, 10022930, 35627592, 5703096, 2842169, 13356334], [12137345, 10423874, 36028095, 6084642, 2876627, 14353897], [12228004, 10455405, 35044597, 5702827, 2849043, 13835798], [12263276, 10491718, 35855317, 5873989, 3110404, 13670944], [12976047, 10927850, 35694638, 6348971, 2899124, 14486535], [12076579, 10176863, 35709244, 5847459, 3181163, 14289164], [12132890, 10615698, 35689807, 5951962, 2845768, 14805192]], 'native': [[22938094, 23332010, 101736882, 18305599, 11896199, 37025979], [22651980, 23422416, 104223656, 18710300, 11863345, 36553417], [22802234, 23504448, 101295141, 18694717, 12340866, 37610732], [24074052, 24236162, 103648198, 19090684, 12371343, 38649022], [24114943, 24396639, 112500037, 18346187, 12301912, 36334404], [22688329, 23419779, 102450000, 18265853, 12164972, 37516346], [23879805, 23949095, 104830661, 19237876, 12054242, 38224978], [23634512, 24009014, 104570882, 18419639, 12420482, 37379170], [24793592, 24175199, 104081723, 18785917, 12377870, 37682121]], 'wasm': [[19280000, 33495000, 118620000, 25885000, 18890000, 50755000], [18870000, 34455000, 118865000, 25810000, 16950000, 49045000], [21520000, 33415000, 119010000, 25985000, 16955000, 60650000], [21025000, 37380000, 152095000, 26450000, 16945000, 48920000], [18740000, 34545000, 123375000, 25950000, 16680000, 49425000], [18660000, 33530000, 117265000, 25655000, 16565000, 49115000], [18570000, 33250000, 125475000, 26815000, 17180000, 53370000], [20185000, 34615000, 121985000, 26985000, 17080000, 52615000], [19460000, 34520000, 121820000, 26630000, 17460000, 51875000]]}
```

## User decision after the repeat gate

**4b.2 FAIL, waived by the user for continuation.** All three fresh runs exceeded 25 ms at 25.70–26.10 ms. This decision supersedes the earlier individual round 2 pass and the provisional marginal status. The ceiling and the gate are unchanged. No further kernel tuning.

The final browser gate cannot be waived. Each of three fresh runs must have p95 frame time ≤33.3 ms over five minutes of driving at 960×540.

## B — instructions at observed trap sites

The existing REA provider was unavailable. The PE hash, decoded block ownership and 4b.2 unsupported-site manifest supplied the probe points. The private i686 loader copy installed first-hit breakpoints before PE TLS callbacks. It restored the original byte and resumed at the instruction. A real guest INT3 stops the trace. This measures presence only. It cannot count calls or measure timing. The recorded run used the existing hidden, muted startup and driving inputs, disposable profile and renderer. Native-port in the source tree is unchanged.

The trace armed 293 unique locations, including the 204 trap PCs and their provisional function entries. It reached frame 2910 and exited successfully. 43 sites executed directly. Another 12 sites had an observed containing function. First-hit probes independently confirmed the entry of each owner classified as observed. The remaining 149 sites lack evidence in this trace and the earlier sample sets. They can still be reached on different paths. Shared blocks retain all candidate owners in the inventory.

The generator now handles CPUID, FNCLEX, FWAIT, STMXCSR, LDMXCSR, REP RET, PSUBQ and UNPCKLPD. A guest INT3 reports a distinct breakpoint fault, including its PC. Of 141 sites removed from the unsupported list, 139 have executable operations and two are explicit guest breakpoints. All 63 remaining unsupported sites retain loud failures. The per-site TSV below is generated by measure/sites/check.py. The separately linked conformance probe takes the single-instruction statements from emitted switch arms. It exercises the linked helpers against expected state on i686 and Wasm. This does not establish execution of the surrounding guest functions.

Both builds use the same generated host CPUID snapshot for the observed single-subleaf selectors. An unknown selector traps. This snapshot is local build data, not a portable model of all CPU features. MXCSR loads and stores model a thread-local register, including its reset value and reserved-bit faults. Arithmetic does not yet reproduce all hardware rounding, denormal, precision and exception side effects. FWAIT checks pending unmasked exceptions. Unsupported guest exception delivery stops explicitly.

```sh
setsid --fork --wait prlimit --as=3221225472 bash measure/sites/build.sh
python3 .bench/sites/run.py trapdrive
driver-wasm-port/.venv/bin/python measure/sites/match.py trapdrive
setsid --fork --wait prlimit --as=3221225472 bash measure/full/all.sh sites
setsid --fork --wait prlimit --as=3221225472 driver-wasm-port/.venv/bin/python measure/sites/check.py build
python3 -u measure/sites/test.py
driver-wasm-port/.venv/bin/python measure/full/audit.py sites
setsid --fork --wait prlimit --as=3221225472 python3 measure/full/check_opt.py sites
python3 measure/full/run.py sites
```

### Per-site list

The observed column includes both exact site hits and owner-only evidence. The status column distinguishes them. A dash means no matching evidence. Legacy targets come from the old discovery list. The other historical sources are native samples. Reproduction uses the original local 4b.2 files, 4a scan, MIT build environment and Stage 0 renderer.

```text
pc	assembly	owners	siteEvidence	ownerEvidence	observed	status	lowering
004b586a	cpuid	004b5860	-	-	no	unobserved	lowered
004b59f0	cpuid	004b5960	probe	probe	yes	site	lowered
004b5a3e	cpuid	004b5960	probe	probe	yes	site	lowered
004b5ae8	cpuid	004b5960	-	probe	yes	owner-only	lowered
004b5b2f	cpuid	004b5960	probe	probe	yes	site	lowered
004b5b84	cpuid	004b5960	probe	probe	yes	site	lowered
004b5c0a	cpuid	004b5960	probe	probe	yes	site	lowered
004b5c5b	cpuid	004b5960	probe	probe	yes	site	lowered
004b5cac	cpuid	004b5960	probe	probe	yes	site	lowered
0075c6ce	int 3	0075c650	-	legacy-target,probe	yes	owner-only	guest-breakpoint
0095ad90	int 3	0095ad90	-	-	no	unobserved	guest-breakpoint
00c28626	fnclex	00c28607	probe	probe	yes	site	lowered
00c28c70	stmxcsr [esp+4]	00c28c60	probe	probe	yes	site	lowered
00c28dae	wait	00c28dad	probe	legacy-target,probe	yes	site	lowered
00c28f48	wait	00c28f34	probe	cpu,legacy-target,probe	yes	site	lowered
00c28f4b	wait	00c28f34	probe	cpu,legacy-target,probe	yes	site	lowered
00c2cde0	stmxcsr [esp+4]	00c2cdd0	probe	probe	yes	site	lowered
00c2cf00	stmxcsr [esp+4]	00c2cef0	-	-	no	unobserved	lowered
00c2cf3c	stmxcsr [esp+4]	00c2cf30	probe	probe	yes	site	lowered
00c2cf90	wait	00c2cf8d	-	-	no	unobserved	lowered
00c2d09c	wait	00c2cf8d	-	-	no	unobserved	lowered
00c2d09d	fnsave [ecx+8]	00c2cf8d	-	-	no	unobserved	unsupported
00c2d0a9	frstor [ecx+8]	00c2cf8d	-	-	no	unobserved	unsupported
00c2d15a	wait	00c2d152	-	-	no	unobserved	lowered
00c2d16e	wait	00c2d152	-	-	no	unobserved	lowered
00c2d2d0	stmxcsr [esp+4]	00c2d2c0	-	-	no	unobserved	lowered
00c2d30c	stmxcsr [esp+4]	00c2d300	probe	probe	yes	site	lowered
00c2d359	wait	00c2d358	-	-	no	unobserved	lowered
00c2e280	stmxcsr [esp+4]	00c2e270	-	-	no	unobserved	lowered
00c2e2bc	stmxcsr [esp+4]	00c2e2b0	-	-	no	unobserved	lowered
00c2e309	wait	00c2e308	-	-	no	unobserved	lowered
00c2e3d0	stmxcsr [esp+4]	00c2e3c0	-	-	no	unobserved	lowered
00c3017e	rep ret	00c30176	probe	probe	yes	site	lowered
00c30959	fnclex	00c3094f	-	-	no	unobserved	lowered
00c309a0	stmxcsr [ebp-8]	00c3094f	-	-	no	unobserved	lowered
00c309a8	ldmxcsr [ebp-8]	00c3094f	-	-	no	unobserved	lowered
00c30a33	wait	00c30a28	probe	probe	yes	site	lowered
00c30af9	wait	00c30a28	probe	probe	yes	site	lowered
00c30bae	stmxcsr [ebp-10h]	00c30a28	-	probe	yes	owner-only	lowered
00c30c7c	stmxcsr [ebp-0Ch]	00c30a28	-	probe	yes	owner-only	lowered
00c34c10	stmxcsr [esp+4]	00c34c00	-	-	no	unobserved	lowered
00c34c4c	stmxcsr [esp+4]	00c34c40	-	-	no	unobserved	lowered
00c34c99	wait	00c34c98	-	-	no	unobserved	lowered
00c34caf	wait	00c34c98	-	-	no	unobserved	lowered
00c34cdc	wait	00c34c98	-	-	no	unobserved	lowered
00c34d3c	stmxcsr [esp+4]	00c34d30	-	-	no	unobserved	lowered
00c34d78	stmxcsr [esp+4]	00c34d6c	-	-	no	unobserved	lowered
00c34dd0	stmxcsr [esp+4]	00c34dc0	-	-	no	unobserved	lowered
00c34e0c	stmxcsr [esp+4]	00c34e00	-	-	no	unobserved	lowered
00c34e59	wait	00c34e58	-	-	no	unobserved	lowered
00c34f20	stmxcsr [esp+4]	00c34f10	-	-	no	unobserved	lowered
00c34f5c	stmxcsr [esp+4]	00c34f50	-	-	no	unobserved	lowered
00c34fa9	wait	00c34fa8	-	-	no	unobserved	lowered
00c35040	stmxcsr [esp+4]	00c35030	-	-	no	unobserved	lowered
00c3507c	stmxcsr [esp+4]	00c35070	-	-	no	unobserved	lowered
00c350c9	wait	00c350c8	-	-	no	unobserved	lowered
00c350df	wait	00c350c8	-	-	no	unobserved	lowered
00c3510c	wait	00c350c8	-	-	no	unobserved	lowered
00c3880d	cpuid	00c387e3	probe	probe	yes	site	lowered
00c38820	cpuid	00c387e3	probe	probe	yes	site	lowered
00c39235	wait	00c39200	-	-	no	unobserved	lowered
00c39243	wait	00c39200	-	-	no	unobserved	lowered
00c3929c	wait	00c39267	probe	probe	yes	site	lowered
00c392b4	wait	00c39267	probe	probe	yes	site	lowered
00c394eb	wait	00c28dad,00c2d358,00c2e308,00c34c98,00c34e58,00c34fa8,00c350c8	-	legacy-target,probe	yes	owner-only	lowered
00c39544	wait	00c2cf8d,00c39505	-	-	no	unobserved	lowered
00c39580	wait	00c2cf8d	-	-	no	unobserved	lowered
00c395a9	wait	00c2cf8d,00c39505	-	-	no	unobserved	lowered
00c3a36a	wait	00c28f2a	probe	all2,probe	yes	site	lowered
00c3a371	wait	00c28f2a	probe	all2,probe	yes	site	lowered
00c3a3a8	wait	00c2e258,00c2e262,00c2e269,00c34d6c	-	-	no	unobserved	lowered
00c3a401	wait	00c28f20	-	-	no	unobserved	lowered
00c3a46a	wait	00c3a42a	-	probe	yes	owner-only	lowered
00c3a488	wait	00c3a42a	probe	probe	yes	site	lowered
00c3a4d5	wait	00c3a42a	-	probe	yes	owner-only	lowered
00c3a503	wait	00c3a42a	-	probe	yes	owner-only	lowered
00c3a589	wait	00c2e240,00c34d30	-	-	no	unobserved	lowered
00c3a6e6	wait	00c3a5e0	-	-	no	unobserved	lowered
00c3a70d	int 6	00c3a6f7	-	-	no	unobserved	unsupported
00c3a718	int 6	00c3a6f7	-	-	no	unobserved	unsupported
00c3a751	int 6	00c3a6f7	-	-	no	unobserved	unsupported
00c3a76c	int 6	00c3a6f7	-	-	no	unobserved	unsupported
00c3a7e1	int 6	00c3a6f7	-	-	no	unobserved	unsupported
00c3a800	int 6	00c3a6f7	-	-	no	unobserved	unsupported
00c3a885	int 6	00c3a6f7	-	-	no	unobserved	unsupported
00c3a8a4	int 6	00c3a6f7	-	-	no	unobserved	unsupported
00c3a929	int 6	00c3a6f7	-	-	no	unobserved	unsupported
00c3a948	int 6	00c3a6f7	-	-	no	unobserved	unsupported
00c3a9cd	int 6	00c3a6f7	-	-	no	unobserved	unsupported
00c3a9ec	int 6	00c3a6f7	-	-	no	unobserved	unsupported
00c3aa71	int 6	00c3a6f7	-	-	no	unobserved	unsupported
00c3aa90	int 6	00c3a6f7	-	-	no	unobserved	unsupported
00c3ab15	int 6	00c3a6f7	-	-	no	unobserved	unsupported
00c3ab34	int 6	00c3a6f7	-	-	no	unobserved	unsupported
00c3afd3	fnstenv [esp]	00c3ade6	-	-	no	unobserved	unsupported
00c3afe2	fldenv [esp]	00c3ade6	-	-	no	unobserved	unsupported
00c3b28b	fnstenv [esp]	00c3b09e	-	-	no	unobserved	unsupported
00c3b29a	fldenv [esp]	00c3b09e	-	-	no	unobserved	unsupported
00c4305a	psubq xmm0,xmm1	00c42fd9	probe	probe	yes	site	lowered
00c4316d	unpcklpd xmm7,xmm7	00c42fd9	probe	probe	yes	site	lowered
00c432d4	unpcklpd xmm0,xmm0	00c42fd9	probe	probe	yes	site	lowered
00c43917	unpcklpd xmm0,xmm0	00c42fd9	-	probe	yes	owner-only	lowered
00c43c33	wait	00c43c7e	-	-	no	unobserved	lowered
00c43c3a	wait	00c43c7e	-	-	no	unobserved	lowered
00c43c8a	wait	00c43c7e	-	-	no	unobserved	lowered
00c43c91	wait	00c43c7e	-	-	no	unobserved	lowered
00c43ca1	wait	00c43c7e	-	-	no	unobserved	lowered
00c43ca8	wait	00c43c7e	-	-	no	unobserved	lowered
00c43cb5	wait	00c43c7e	-	-	no	unobserved	lowered
00c43cc7	wait	00c43cc1	-	-	no	unobserved	lowered
00c43cdb	wait	00c43cc1	-	-	no	unobserved	lowered
00c43d08	wait	00c43cf5	-	-	no	unobserved	lowered
00c43d09	fnsave [esi+8]	00c43cf5	-	-	no	unobserved	unsupported
00c43d14	frstor [esi+8]	00c43cf5	-	-	no	unobserved	unsupported
00c44851	wait	00c4484b	-	-	no	unobserved	lowered
00c44864	fnclex	00c4485b	-	-	no	unobserved	lowered
00c44872	wait	00c4486c	-	-	no	unobserved	lowered
00c448ad	wait	00c44895	-	-	no	unobserved	lowered
00c448b3	wait	00c44895	-	-	no	unobserved	lowered
00c448bf	wait	00c44895	-	-	no	unobserved	lowered
00c448c0	wait	00c44895	-	-	no	unobserved	lowered
00c448d1	wait	00c44895	-	-	no	unobserved	lowered
00c448df	wait	00c44895	-	-	no	unobserved	lowered
00c448ea	wait	00c44895	-	-	no	unobserved	lowered
00c44914	ldmxcsr [ebp+8]	00c448ed	-	-	no	unobserved	lowered
00c44944	ldmxcsr [ebp+8]	00c44936	-	-	no	unobserved	lowered
00c44955	ldmxcsr [ebp+8]	00c448ed	-	-	no	unobserved	lowered
00c44bd1	unpcklpd xmm7,xmm7	00c4497e	probe	probe	yes	site	lowered
00c44bdd	unpcklpd xmm1,xmm7	00c4497e	probe	probe	yes	site	lowered
00c45615	wait	00c45609	-	-	no	unobserved	lowered
00c4561c	wait	00c45609	-	-	no	unobserved	lowered
00c45981	unpcklpd xmm0,xmm0	00c4570e	-	-	no	unobserved	lowered
00c4598d	unpcklpd xmm1,xmm0	00c4570e	-	-	no	unobserved	lowered
00c49f19	unpcklpd xmm1,xmm1	00c49ece	-	-	no	unobserved	lowered
00c49f56	unpcklpd xmm0,xmm0	00c49ece	-	-	no	unobserved	lowered
00c4a07e	unpcklpd xmm0,xmm0	00c4a07e	-	-	no	unobserved	lowered
00c4a186	wait	00c4a07e	-	-	no	unobserved	lowered
00c4a347	unpcklpd xmm0,xmm0	00c4a33e	-	-	no	unobserved	lowered
00c4a3dc	unpcklpd xmm6,xmm6	00c4a33e	-	-	no	unobserved	lowered
00c4a5ae	unpcklpd xmm7,xmm7	00c4a5ae	-	-	no	unobserved	lowered
00c4a62e	shufpd xmm3,xmm3,1	00c4a5ae	-	-	no	unobserved	unsupported
00c4a6cc	shufpd xmm3,xmm3,1	00c4a5ae	-	-	no	unobserved	unsupported
00c4a743	unpcklpd xmm2,xmm2	00c4a5ae	-	-	no	unobserved	lowered
00c4a75e	unpcklpd xmm2,xmm2	00c4a5ae	-	-	no	unobserved	lowered
00c4a7b8	shufpd xmm3,xmm3,1	00c4a5ae	-	-	no	unobserved	unsupported
00c4a8e9	unpcklpd xmm1,xmm1	00c4a89e	-	-	no	unobserved	lowered
00c4a926	unpcklpd xmm0,xmm0	00c4a89e	-	-	no	unobserved	lowered
00c577ec	stmxcsr [esp+4]	00c577e0	probe	probe	yes	site	lowered
00c577f5	stmxcsr [esp+4]	00c577e0	probe	probe	yes	site	lowered
00c57807	ldmxcsr [esp+4]	00c577e0	probe	probe	yes	site	lowered
00c57871	stmxcsr [esp+4]	00c577e0	probe	probe	yes	site	lowered
00c57886	ldmxcsr [esp+4]	00c577e0	probe	probe	yes	site	lowered
00c70008	emms	00c6ff80	-	-	no	unobserved	unsupported
00c8cebf	cpuid	00c8ce90	probe	probe	yes	site	lowered
00c8ceec	cpuid	00c8ce90,00c8cee0	probe	probe	yes	site	lowered
00c8f2fe	emms	00c8f1b0	-	-	no	unobserved	unsupported
00c8f660	emms	00c8f520	-	-	no	unobserved	unsupported
00c8fa91	emms	00c8f880	-	-	no	unobserved	unsupported
00c8ff73	emms	00c8fd30	-	-	no	unobserved	unsupported
00cd13b5	stmxcsr [esp]	00cd13b0	-	-	no	unobserved	lowered
00cd13c4	ldmxcsr [esp]	00cd13b0	-	-	no	unobserved	lowered
00cd13e9	stmxcsr [esp+8]	00cd13b0	-	-	no	unobserved	lowered
00cd13fb	ldmxcsr [esp+8]	00cd13b0	-	-	no	unobserved	lowered
00ceb007	cpuid	00ceaff0	probe	probe	yes	site	lowered
00ceb108	cpuid	00ceb050	-	probe	yes	owner-only	lowered
00ceb1d0	cpuid	00ceb170	probe	legacy-target,probe	yes	site	lowered
00ceb77d	cpuid	00ceb720	-	probe	yes	owner-only	lowered
00ceb7f2	cpuid	00ceb720	-	probe	yes	owner-only	lowered
00ceb898	cpuid	00ceb860	probe	probe	yes	site	lowered
00ceb8a8	cpuid	00ceb860	probe	probe	yes	site	lowered
00cfe91d	cpuid	00cfe900	probe	probe	yes	site	lowered
00cfe947	cpuid	00cfe900	probe	probe	yes	site	lowered
00cfe993	rdtsc	00cfe983	-	-	no	unobserved	unsupported
00cfe9b3	rdtsc	00cfe996	-	-	no	unobserved	unsupported
00cfe9b7	hlt	00cfe996	-	-	no	unobserved	unsupported
00cfe9b8	rdtsc	00cfe9b8	-	-	no	unobserved	unsupported
00cfe9db	mov ds,eax	00cfe9ca	-	-	no	unobserved	unsupported
00cfe9f8	pop ds	00cfe9ca	-	-	no	unobserved	unsupported
00cfea47	wait	00cfe9ff	-	-	no	unobserved	lowered
00d00f3f	pmuludq mm2,mm0	00d00f00	-	-	no	unobserved	unsupported
00d00f46	pmuludq mm4,mm0	00d00f00	-	-	no	unobserved	unsupported
00d00f4d	pmuludq mm6,mm0	00d00f00	-	-	no	unobserved	unsupported
00d00f54	pmuludq mm7,mm0	00d00f00	-	-	no	unobserved	unsupported
00d00f76	pmuludq mm2,mm0	00d00f00	-	-	no	unobserved	unsupported
00d00f81	pmuludq mm4,mm0	00d00f00	-	-	no	unobserved	unsupported
00d00f8b	pmuludq mm6,mm0	00d00f00	-	-	no	unobserved	unsupported
00d00f9d	pmuludq mm3,mm0	00d00f00	-	-	no	unobserved	unsupported
00d0100d	emms	00d00f00	-	-	no	unobserved	unsupported
00d052a7	emms	00d04e00	-	-	no	unobserved	unsupported
00d056a3	pmuludq mm5,mm4	00d05600	-	-	no	unobserved	unsupported
00d056af	pmuludq mm5,[esp+14h]	00d05600	-	-	no	unobserved	unsupported
00d056b4	pmuludq mm3,mm5	00d05600	-	-	no	unobserved	unsupported
00d056d0	pmuludq mm0,mm4	00d05600	-	-	no	unobserved	unsupported
00d056d3	pmuludq mm1,mm5	00d05600	-	-	no	unobserved	unsupported
00d05703	pmuludq mm0,mm4	00d05600	-	-	no	unobserved	unsupported
00d05706	pmuludq mm1,mm5	00d05600	-	-	no	unobserved	unsupported
00d05740	pmuludq mm5,mm4	00d05600	-	-	no	unobserved	unsupported
00d0574f	pmuludq mm5,[esp+14h]	00d05600	-	-	no	unobserved	unsupported
00d05754	pmuludq mm3,mm5	00d05600	-	-	no	unobserved	unsupported
00d05774	pmuludq mm0,mm4	00d05600	-	-	no	unobserved	unsupported
00d05777	pmuludq mm1,mm5	00d05600	-	-	no	unobserved	unsupported
00d057b0	pmuludq mm0,mm4	00d05600	-	-	no	unobserved	unsupported
00d057b3	pmuludq mm1,mm5	00d05600	-	-	no	unobserved	unsupported
00d057ed	emms	00d05600	-	-	no	unobserved	unsupported
```

### Trace and build output

```text
[probe] armed 293
native trace completed {'frame': '2910', 'ticks': '1770720631658', 'draws': '1482', 'frequency': '1000000000'}
first hits 68 unique 68 last frame 2576
all observed owners confirmed by native entry probes
sites 204 probe points 293
unobserved 149 {'cpuid': 1, 'int3': 1, 'stmxcsr': 18, 'wait': 46, 'fnsave': 2, 'frstor': 2, 'fnclex': 2, 'ldmxcsr': 6, 'int': 16, 'fnstenv': 2, 'fldenv': 2, 'unpcklpd': 12, 'shufpd': 3, 'emms': 8, 'rdtsc': 3, 'hlt': 1, 'mov': 1, 'pop': 1, 'pmuludq': 22}
site 43 {'cpuid': 17, 'fnclex': 1, 'stmxcsr': 7, 'wait': 10, 'repz ret': 1, 'psubq': 1, 'unpcklpd': 4, 'ldmxcsr': 2}
owner-only 12 {'cpuid': 4, 'int3': 1, 'stmxcsr': 2, 'wait': 4, 'unpcklpd': 1}
evidence and disposition {('unobserved', 'lowered'): 85, ('site', 'lowered'): 43, ('owner-only', 'lowered'): 11, ('owner-only', 'guest-breakpoint'): 1, ('unobserved', 'guest-breakpoint'): 1, ('unobserved', 'unsupported'): 63}
instruction checks 139 negative checks [('0x75c6ce', 6), ('0x95ad90', 6), ('0xc28dae', 8), ('0xc309a8', 7)]
elapsed=23.73 peak_KiB=231196
fused {'instructions': 1657916, 'calls': 125834, 'returns': 65979, 'xmm locals': 14813, 'fault/atomic': 96, 'external jump': 2614, 'direct leaf calls': 3999, 'entries': 52842, 'span': 284, 'ownership': 1176, 'external continuation': 93, 'control state': 12, 'opaque CPU access': 154, 'opaque': 1}
elapsed=12.61 peak_KiB=128392
native compile units 553 seconds 271.73532791499997
native link seconds 1.5411829489999036 bytes 149758648
wasm compile units 553 seconds 176.7331879620001
wasm link seconds 0.5818373090000932 bytes 104328122
elapsed=450.64 peak_KiB=578664
tree peak KiB 736272
roots with switch arm 61644 of 61644
switch arms 2893806 largest region arms 125 verified sites {'calls': 18719, 'jumps': 1560, 'traps': 63}
trap classes {'fnsave': 2, 'frstor': 2, 'int': 16, 'fnstenv': 2, 'fldenv': 2, 'shufpd': 3, 'emms': 8, 'rdtsc': 3, 'hlt': 1, 'mov': 1, 'pop': 1, 'pmuludq': 22}
native objects 553 warnings 0
wasm objects 553 warnings 0
unsupported sites remaining 63 removed 141
emitted masks checked 427761 zero 117713 partial 109279 all 200769 call barriers 206100
native 553 objects -O2 checked, poll helper ops0000.c op229
  %9 = load volatile i32, ptr %8, align 1
wasm 553 objects -O2 checked, poll helper ops0000.c op229
  %6 = load volatile i32, ptr %4, align 1
i686 arm checks passed 139
-4 trap source=0075c6ce target=0075c6ce reason=6
-4 trap source=0095ad90 target=0095ad90 reason=6
-4 trap source=00c28dae target=00c28dae reason=8
-4 trap source=00c309a8 target=fff69f44 reason=7
Wasm arm checks passed 139
trap 75c6ce 75c6ce 6
trap 95ad90 95ad90 6
trap c28dae c28dae 8
trap c309a8 f678 7
native startup through tests and exit ms 2.999693999754527 peak KiB 20952 probe=1 unwind=321
native negative 0 -4 trap source=0040810c target=00000000 reason=1
native negative 1 -4 trap source=0040810c target=00401002 reason=1
native negative 2 -4 trap source=00c2d09d target=00c2d09d reason=2
native negative 3 -4 trap source=00401054 target=00404e30 reason=3
Google Chrome 159.0.8154.112
Chrome process tree sampled peak RSS KiB 1586560
{"bytes":104328122,"isolated":true,"shared":134217728,"fetch_ms":97.35999999986961,"compile_ms":132.51500000013039,"instantiate_ms":4.015000000130385,"startup_ms":234.4049999997951,"unwind":321,"probe":1,"traps":[[4227340,0,1],[4227340,4198402,1],[12767389,12767389,2],[4198484,4214320,3]]}
```

## C — real guest SEH and CRT unwinding

**PASS for the tested transfers on i686 and Wasm.** The complete generated registration list is in `.bench/eh/registrations.tsv` (owner, registration site, family, handler, metadata and personality). `.bench/eh/jumps.tsv` lists the CRT non-local jump callers. These are static candidates. The manifests below distinguish selection by the scanner from execution by a test. The earlier scope-token proof is separate.

The bindings walk the guest thread's FS chain and invoke lifted Driver handlers with the actual registration, EXCEPTION_RECORD and i386 context. Driver performs cookie checks, filter evaluation, destructor calls, state changes, cleanup and guest stack restoration. Host calls propagate UNWIND to the activation containing the selected frame, then dispatch the landing PC with no new return address. CRT jump environments belong to live activations on the same thread. The PE image is data only. The three OS import slots are bound to RaiseException, RtlUnwind and image VirtualQuery shims. CRT thread data is supplied per thread. Generated B units and compiler settings are unchanged.

* Inject an access violation after SEH4 registration. Check the actual filter, landing, caller cleanup and returned registers.
* Inject a call into a static initializer while an SEH3 scope is active. In its callback invoke the guest C++ throw helper with a real throw descriptor and a zero-initialized exception object. Verify personality search and termination, the SEH3 filter, one exception destructor with the expected final vtable, one unwind funclet after the state change, and the static guard cleared. Verify callee cleanup.
* Use the actual setjmp caller with the initializer as callback. Invoke longjmp with zero in its nested call. Check a single C++ cleanup, EAX equal to one on resumption, matching saved ESP, the previous jump-buffer link and final stack. Every test checks EBX, ESI, EDI, EBP, ESP, EIP and FS head. A second dispatch of the landing PC is the owning activation consuming the transfer. Only that dispatch executes the landing instructions.

These are targeted injected tests in separate guest contexts. No claim of coverage for every registration, C++ catch/rethrow, collided or nested exceptions, arbitrary context edits, asynchronous hardware delivery or concurrent gameplay. Unsupported transfers fail closed. No gameplay evidence is inferred from these harness calls. Wasm runs in Node.

Commands and raw output follow. Trace columns are event, PC or test number, ESP and FS head. 03–05 show injection, 10 dispatch, 11 unwind dispatch, 20 return and 21 completed assertions.

```sh
driver-wasm-port/.venv/bin/python measure/eh/map.py > .bench/eh/map.log
setsid --fork --wait prlimit --as=3221225472 python3 measure/eh/build.py > .bench/eh/build.log 2>&1
python3 measure/eh/test.py
cat .bench/eh/map.log .bench/eh/build.log .bench/eh/jumps.tsv
```

```text
CRT caller/save/restore/transfer/resume 005ea770 00c2d470 00c2da84 00c2db2e 005ea798
registration sites 706 {'C++': 612, 'SEH4': 4, 'SEH3': 7, 'local-unwind-guard': 2, 'SEH4-prolog': 79, 'translator-guard': 2} CFG owners 706 unowned 0 handlers 510
C++ metadata 504 personality 00c31288 SEH3/4 00c357e8 00c30d40 CRT thread data 00c377c5
funclets {'catch': 68, 'unwind': 1180}
SEH3 entry/inject/filter/landing 00ceb050 00ceb100 00ceb13e 00ceb144
SEH4 entry/inject/filter/landing 00c3e9d0 00c3e940 00c3ea5b 00c3ea6f
C++ entry/thunk/callback/throw/descriptor/destructor/action/flag 00ac1390 00d06c9a 00b43eb0 00c315e1 00efb394 00c48386 00d06c8c 016e52f8
native linked 149777016
wasm linked 104335832
owners	site	kind	target
005efd80	005efd9c	longjmp	00c2da84
005ea770	005ea793	setjmp	00c2d470
005f1d10	005f1da3	longjmp	00c2da84
005f9df0	005f9e8e	longjmp	00c2da84
005f5f30	005f612b	longjmp	00c2da84
005f61e0	005f6445	longjmp	00c2da84
005f61e0	005f6638	longjmp	00c2da84
005fade0	005fb078	longjmp	00c2da84
00605f20	006060c5	longjmp	00c2da84
00606f30	006071e5	longjmp	00c2da84
005fa490	005fa74d	longjmp	00c2da84
005fa830	005fac4f	longjmp	00c2da84
005fa830	005fac67	longjmp	00c2da84
native exit 0
04 00c3e940 esp=109ca020 fs0=109ca040
10 00dc9184 esp=109ca00c fs0=109ca040
10 00c30d40 esp=109c9ff8 fs0=109ca040
10 00c3ea5b esp=109c9fb8 fs0=109ca040
10 00dc90d4 esp=109c9fa8 fs0=109ca040
10 00c3ea6f esp=109c9fcc fs0=109ca040
10 00c3ea6f esp=109c9fcc fs0=109ca040
20 00000000 esp=109ca05c fs0=ffffffff
21 00000004 esp=109ca05c fs0=ffffffff
03 00ceb100 esp=109ea028 fs0=109ea040
05 00b43eb0 esp=109e9f68 fs0=109ea014
10 00c315e1 esp=109e9f5c fs0=109ea014
10 00dc9184 esp=109e9f24 fs0=109ea014
10 00d06c9a esp=109e9f10 fs0=109ea014
10 00c31288 esp=109e9f10 fs0=109ea014
10 00c357e8 esp=109e9f10 fs0=109ea014
10 00ceb13e esp=109e9ee8 fs0=109ea014
10 00c48386 esp=109e9ea4 fs0=109e9ec0
10 00dc90d4 esp=109e9ec4 fs0=109ea014
11 00d06c9a esp=109e9eb0 fs0=109ea014
11 00c31288 esp=109e9eb0 fs0=109ea014
11 00d06c8c esp=109e9dec fs0=109e9e3c
10 00ceb144 esp=109e9ef0 fs0=109ea040
10 00ceb144 esp=109e9ef0 fs0=109ea040
20 00000000 esp=109ea05c fs0=ffffffff
21 00000003 esp=109ea05c fs0=ffffffff
10 00c2d470 esp=109c9ff0 fs0=ffffffff
05 00b43eb0 esp=109c9f34 fs0=109c9fe0
10 00c2da84 esp=109c9f28 fs0=109c9fe0
10 00dc90d4 esp=109c9eb8 fs0=109c9fe0
11 00d06c9a esp=109c9ea4 fs0=109c9fe0
11 00c31288 esp=109c9ea4 fs0=109c9fe0
11 00d06c8c esp=109c9de0 fs0=109c9e30
10 005ea798 esp=109c9ff4 fs0=ffffffff
10 005ea798 esp=109c9ff4 fs0=ffffffff
20 00000000 esp=109ca05c fs0=ffffffff
21 00000005 esp=109ca05c fs0=ffffffff
wasm exit 0
04 00c3e940 esp=040497a4 fs0=040497c4
10 00dc9184 esp=04049790 fs0=040497c4
10 00c30d40 esp=0404977c fs0=040497c4
10 00c3ea5b esp=0404973c fs0=040497c4
10 00dc90d4 esp=0404972c fs0=040497c4
10 00c3ea6f esp=04049750 fs0=040497c4
10 00c3ea6f esp=04049750 fs0=040497c4
20 00000000 esp=040497e0 fs0=ffffffff
21 00000004 esp=040497e0 fs0=ffffffff
03 00ceb100 esp=040697ac fs0=040697c4
05 00b43eb0 esp=040696ec fs0=04069798
10 00c315e1 esp=040696e0 fs0=04069798
10 00dc9184 esp=040696a8 fs0=04069798
10 00d06c9a esp=04069694 fs0=04069798
10 00c31288 esp=04069694 fs0=04069798
10 00c357e8 esp=04069694 fs0=04069798
10 00ceb13e esp=0406966c fs0=04069798
10 00c48386 esp=04069628 fs0=04069644
10 00dc90d4 esp=04069648 fs0=04069798
11 00d06c9a esp=04069634 fs0=04069798
11 00c31288 esp=04069634 fs0=04069798
11 00d06c8c esp=04069570 fs0=040695c0
10 00ceb144 esp=04069674 fs0=040697c4
10 00ceb144 esp=04069674 fs0=040697c4
20 00000000 esp=040697e0 fs0=ffffffff
21 00000003 esp=040697e0 fs0=ffffffff
10 00c2d470 esp=04049774 fs0=ffffffff
05 00b43eb0 esp=040496b8 fs0=04049764
10 00c2da84 esp=040496ac fs0=04049764
10 00dc90d4 esp=0404963c fs0=04049764
11 00d06c9a esp=04049628 fs0=04049764
11 00c31288 esp=04049628 fs0=04049764
11 00d06c8c esp=04049564 fs0=040495b4
10 005ea798 esp=04049778 fs0=ffffffff
10 005ea798 esp=04049778 fs0=ffffffff
20 00000000 esp=040497e0 fs0=ffffffff
21 00000005 esp=040497e0 fs0=ffffffff
```

## D — Stage 4c FAIL, stopped at first mismatch

**Batch 3 failed at frame 2378 in 0040b1c0.** The original x87 status word was 0x0025 and the lift produced 0x0020. Bits 0 and 2 (invalid operation and divide by zero) differed with identical control words of 0x027f. This batch was already isolated to one function. No further bisection, retry, tuning, waiver or progression to 4d. The snapshot has three fast calls started and zero completed matches. The first failing thread stops the process, so the snapshot does not establish three distinct mismatches. The profiler's later game-exited error follows that stop. There is no driving CPU window for this run.

The first mismatching call passed the preceding GPR, arithmetic and direction flag, stack, output-buffer and XMM checks before the x87 comparison. The generated root body in the local code0001.c uses X87R and X87R2 for square roots and division. The MIT helpers return numerical values and do not accumulate those x87 exceptions in CPU.fsw. fsw_get only merges TOP. This accounts for missing sticky bits. No per-instruction fault trace or operands were saved, so the exact instruction setting each bit is undetermined. Any subsequent generator or flag change requires renewed verification.

**Coverage.** The three disjoint runs installed and executed 18 distinct functions. All observed comparisons matched for 17 of them across the two completed runs, totaling 48,862,696 equal calls. The rest of the image remains unverified. The scope is a partial differential test. Original pages remain executable and the original is still used as the reference. No claim of a wholly replaced game or of 4d performance.

**How the test works.** Build a private native-port loader from the checked-in tree. Use sampled entries with closed control flow, bounded stack use, a single cleanup convention, and known writes. Install once before guest TLS callbacks. Save registers and FP state on each calling thread's stack, run the original entry prefix and unmodified remainder with an observer return address, restore the inputs, then invoke the actual lifted entry on the same guest stack. Compare GPRs, continuation and cleanup, flags, the 256 bytes below entry ESP, the admitted 16-byte destination when present, XMM lanes, x87 control/status and tag occupancy, and MXCSR. Return the matched lifted GPR, flag, XMM and memory results. The isolated x87 test requires an empty initial FP stack. This does not compare arbitrary heap writes, all saved x87 data registers or a full memory snapshot. The two executions are sequential within each call. No process-wide freeze protects shared inputs or provisional reference writes, so races remain a risk.

**Path counts.** Count started invocations atomically by exact entry and record equal calls separately. audit.py checks the generated guard for each invoked entry and the unmodified page table. An exact fused entry hits its fast body. A rejected body or alternate PC uses the generic switch. These batches are leaves, so there are no hidden nested direct calls. The two generic scalar entries use jump tables, and the two generic SIMD bodies exceed the fusion size limit. Counts are calls, not page transitions. Each row below gives PC, path, started, equal. The same private executable ran all three batches with different ID intervals. C runtime objects are linked, with no fixture dispatcher enabled in these ordinary leaf calls. No kernel, generator or optimization adjustment.

**Time in 00baee00.** The original gameplay baseline has 26 user CPU samples in its decoded blocks, all on the leader, totaling 8,663,772 ns in the 150-frame window, or **0.057758 ms/frame**. This is period-weighted sampling, with limited precision and no per-call timing claim. CPU ms/frame comes from per-thread schedstat deltas between frame barriers, process CPU from its CPU clock. The other runs include full differential overhead. Lookup samples there measure only PCs in the PE, excluding the bridge, relocated prefix and lift. Function counts cover the full run to the snapshot, CPU only the indicated interval.

Commands from the game root follow. The baseline used .bench/d/base.py, a copy of measure/run.py pointing to the same period-enabled profile.py produced by measure/diff/run.py. The equivalent command is shown. Perf receives SIGINT after the second barrier. Full run.log, frames.tsv, samples, cpu.json and perf.data stay in the local run directories where produced. The first-failure record in .bench/d3/error.bin is decoded as ID, function, field index, original and lifted. Failure 10 compares packed FSW:FCW.

```sh
ALL_THREADS=1 PROFILE=1 python3 .bench/d/base.py dbase  # equivalent to python3 measure/diff/run.py dbase
setsid --fork --wait prlimit --as=3221225472 python3 measure/diff/build.py
python3 measure/diff/audit.py
python3 measure/diff/report.py dbase
python3 -u measure/diff/run.py d1 1
python3 -u measure/diff/run.py d2 2
python3 -u measure/diff/run.py d3 3  # exit 1, stop
python3 measure/diff/report.py d3
python3 measure/diff/totals.py d1 d2 d3
sha256sum .bench/{d1,d2,d3}/native-port/peloader
```

```text
== d/build.log ==
batch,fast {(1, 1): 11, (1, 0): 2, (2, 1): 2, (2, 0): 2, (3, 1): 1}
generated 163 stubs -> imports_gen.h
  41 stubs default to ret 0 (arity unknown: network/ordinal/Bink/Uplay)
linked bytes 149919692
== d/audit.log ==
551 B objects in link order 495ea453099e67d09fa5cf41996d3639ea6e697635d417e091f3351be916e0b5
clang -m32 -march=i686 -msse2 -mfpmath=sse -fno-pie -isystem .bench/4b/sys/usr/include -ffp-contract=off -fno-strict-aliasing -fno-delete-null-pointer-checks -fno-math-errno -fwrapv -I.bench/mit/runtime -Imeasure/full -I.bench/4b/sites -O2
004f1f30 3855 body
005ab530 6821 body
006a4e10 10814 switch
006c9230 11394 body
007cfb00 15595 body
0087ea60 18394 switch
0088c900 18617 body
008cd230 19650 body
00baee00 31454 body
00bb8370 31603 body
00bc29d0 31769 body
00bd0380 31987 body
00c8b410 34980 body
004085d0 117 body
00408f70 127 body
00b98a90 31098 switch
00b9c290 31154 switch
0040b1c0 161 body
== dbase/report ==
begin end pid 2650 2800 26756 wall ms/f 20.64326374
tid CPU_ms/f lookup_samples lookup_period_ns lookup_sampled_ms/f
26756 4.090983 26 8663772 0.057758
26758 4.125472 0 0 0.000000
26759 3.173436 0 0 0.000000
26760 3.298369 0 0 0.000000
26761 0.771914 0 0 0.000000
26762 0.943228 0 0 0.000000
26763 0.864880 0 0 0.000000
26764 7.967630 0 0 0.000000
26765 0.000000 0 0 0.000000
26766 0.000000 0 0 0.000000
26767 0.186471 0 0 0.000000
26781 0.000000 0 0 0.000000
26782 1.036925 0 0 0.000000
26783 0.000000 0 0 0.000000
26786 0.202249 0 0 0.000000
process 26.661557 26 8663772 0.057758
== d/d1.log ==
[diff] IDs 0 through 12
[perf] end=2701 frames=60 fps=46.590 ms/frame=21.464 draws/frame=1348.92 interval=0
[perf] end=2761 frames=60 fps=50.198 ms/frame=19.921 draws/frame=1416.45 interval=0
[diff] snapshot frame=2910 mismatch=0
perf exit -2
[diff] snapshot frame=2910 mismatch=0
perf exit -2
0
snapshot 2910 installed IDs 0 12 failure 0
004f1f30 fast 2179 2179
005ab530 fast 103420 103420
006a4e10 generic 29283 29283
006c9230 fast 584387 584387
007cfb00 fast 892 892
0087ea60 generic 45928 45928
0088c900 fast 8231 8231
008cd230 fast 46210 46210
00baee00 fast 824093 824093
00bb8370 fast 33732 33732
00bc29d0 fast 1044559 1044559
00bd0380 fast 3886 3886
00c8b410 fast 65232 65232
totals {'installed': 13, 'executed': 13, 'compared': 13, 'fast': 2716821, 'equal_calls': 2792032, 'generic': 75211}
begin end pid 2650 2800 27125 wall ms/f 19.790508633333335
tid CPU_ms/f lookup_samples lookup_period_ns lookup_sampled_ms/f
27125 4.399048 32 10663104 0.071087
27127 4.053966 0 0 0.000000
27128 3.150893 0 0 0.000000
27129 3.090140 0 0 0.000000
27130 0.603840 0 0 0.000000
27131 0.611193 0 0 0.000000
27132 0.526256 0 0 0.000000
27139 7.874533 0 0 0.000000
27140 0.000000 0 0 0.000000
27141 0.000000 0 0 0.000000
27142 0.172051 0 0 0.000000
27150 0.000000 0 0 0.000000
27151 1.193232 0 0 0.000000
27152 0.000000 0 0 0.000000
27212 0.224494 0 0 0.000000
process 25.899471 32 10663104 0.071087
== d/d2.log ==
[diff] IDs 13 through 16
[perf] end=2701 frames=60 fps=34.740 ms/frame=28.786 draws/frame=1366.63 interval=0
[perf] end=2761 frames=60 fps=35.088 ms/frame=28.500 draws/frame=1511.27 interval=0
[diff] snapshot frame=2910 mismatch=0
perf exit -2
[diff] snapshot frame=2910 mismatch=0
perf exit -2
0
snapshot 2910 installed IDs 13 16 failure 0
004085d0 fast 33357453 33357453
00408f70 fast 7114681 7114681
00b98a90 generic 1104730 1104730
00b9c290 generic 4493800 4493800
totals {'installed': 4, 'executed': 4, 'compared': 4, 'fast': 40472134, 'equal_calls': 46070664, 'generic': 5598530}
begin end pid 2650 2800 27277 wall ms/f 26.865290406666666
tid CPU_ms/f lookup_samples lookup_period_ns lookup_sampled_ms/f
27277 16.075029 35 11662770 0.077752
27281 18.105457 0 0 0.000000
27283 18.072855 0 0 0.000000
27284 17.966742 0 0 0.000000
27285 7.272650 0 0 0.000000
27287 9.314068 0 0 0.000000
27288 7.693854 0 0 0.000000
27291 10.581095 0 0 0.000000
27292 0.000000 0 0 0.000000
27293 0.000000 0 0 0.000000
27294 0.211839 0 0 0.000000
27302 0.000000 0 0 0.000000
27303 1.309921 0 0 0.000000
27304 0.000000 0 0 0.000000
27370 2.120698 0 0 0.000000
process 108.724280 35 11662770 0.077752
== d/d3.log ==
[diff] IDs 17 through 17
[diff] snapshot frame=2378 mismatch=10
                               ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
RuntimeError: game exited
1
snapshot 2378 installed IDs 17 17 failure 10
0040b1c0 fast 3 0
totals {'installed': 1, 'executed': 1, 'compared': 0, 'fast': 3, 'equal_calls': 0}
first mismatch 00000011 0040b1c0 00000000 0025027f 0020027f
== d/error.log ==
snapshot 2378 installed IDs 17 17 failure 10
0040b1c0 fast 3 0
totals {'installed': 1, 'executed': 1, 'compared': 0, 'fast': 3, 'equal_calls': 0}
first mismatch 00000011 0040b1c0 00000000 0025027f 0020027f
FCW original=027f lifted=027f FSW original=0025 lifted=0020 XOR=0005
status bits differing [0, 2]
== d/totals.log ==
installed 18 executed 18 fully matched on observed calls 17 unverified ['0040b1c0'] {'fast': 43188958, 'matched': 48862696, 'generic': 5673741}
c434a908c184620a91026319fa5fbc27a4ec522b23923985be7bbf0403a8b16d  .bench/d1/native-port/peloader
c434a908c184620a91026319fa5fbc27a4ec522b23923985be7bbf0403a8b16d  .bench/d2/native-port/peloader
c434a908c184620a91026319fa5fbc27a4ec522b23923985be7bbf0403a8b16d  .bench/d3/native-port/peloader
```

## Standalone x87 correction after D

**PASS for the standalone CW 027F suite. Stage 4c remains FAILED.** No application image, application fixtures or native loader used. Changing the generator and per-thread state invalidates prior verification for a future build. No gate change.

The real i386 oracle, native lift and Node Wasm produced byte-identical traces for 12,322 records, including the full 16-bit status at each checkpoint and all result bits. No masked comparisons, NaN substitutions or tolerances. Each target previously mismatched 11,127 records. After FNCLEX the clean zero/negative pair ends at 0005. A preceding inexact square root supplies the precision bit. With that seed the sequence is 0020 → 0024 → 0025. A separate call-boundary replay imports only the incoming status measured after the seed. The original generator stayed at 0020 through both calls. The fixed lift also produces the correct sequence from a clean start without importing any hardware state.

**Scope.** Input bit patterns cover both signs of zero, negative numbers, infinities, quiet and signaling NaNs, subnormals, exact and inexact results, extreme exponents, rounding boundaries and deterministic random operands. The generator handles memory and register forms of division, reverse division, popping variants, square root, FLD, stack copies and swaps, and binary32/64 storage. It retains a separate exponent per x87 slot when a 53-bit result is outside binary64 range. Exact significand products determine precision and rounding direction. Stores round to nearest even, including underflow detection at the precision boundary. Remaining limits include modes other than the requested 53-bit nearest mode, unmasked exception delivery, 80-bit memory operands and unrelated x87 operations. Extended values going into unsupported ordinary-double consumers and results outside the implemented extended normal exponent range trap. No claim of general x87 emulation.

**Reproduce from the workspace root** with the existing pinned MIT checkout, multilib headers and Wasm SDK. The raw frontend accepts straight-line functions separated by RET. The baseline selects the original MIT instruction emission for raw tests and reads the pre-fix runtime header from commit 50cc9fc. Both routes use the same object bytes and optimization settings. The oracle links hand-written standalone assembly with a -m32 C harness. The harness passes raw integers and reads raw memory. The build checks for relocations, disassembles the linked probe region, compares every byte to the raw input and rejects SSE instructions there. Generated code, binaries and complete traces stay local under .bench/x87.

```sh
bash measure/x87/run.sh > .bench/x87/final.log 2>&1
cat .bench/x87/final.log
grep -m1 'model name' /proc/cpuinfo
node --version
clang --version | head -1
sed -n '/<reset87>:/,/^$/p; /<div64>:/,/^$/p; /<reverse64>:/,/^$/p; /<reciprocal64>:/,/^$/p' .bench/x87/hardware/linked.asm
grep -E '^(wide_ratio large/denormal|wide_double_div large/denormal|clear87 final|narrow tininess|narrow normal_0_0)' .bench/x87/hardware/oracle.txt
```

The log order is hardware, before, after. Each trace row gives function, label, operand bits, result bits and five 16-bit checkpoint slots. Unused slots are zero. The reset probe also checks FNSTCW. Raw timing rows give operation count, five elapsed times in ns and median ns per arithmetic operation. The chain bodies execute 32 dependent operations per call, warmed up for 20,000 calls and timed for 100,000 calls per sample on CPU 3. Input is 2 with memory divisor or reverse numerator 3. Times include dispatch, load, store and observation overhead. The generic chain observes status inside the function. The fast body has a separate status observer on return. Arithmetic is substantially slower with the corrected flags. Full raw data follows.

```text
text bytes 962 functions 28 SHA256 9ce738ee25ba5c73f1c04a146f52acfe07dc5183f9ce3dbbd9312fd79ac8f2e1
linked ELF32 bytes identical, no SSE in probes
oracle records 12322
clear87 clean:clear 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
reciprocal64 clean:zero 0000000000000000 0000000000000000 7ff0000000000000 3800 3800 3000 3804 0004
reciprocal64 clean:negative bff0000000000000 0000000000000000 fff8000000000000 3804 3805 3005 3805 0005
clear87 sticky:clear 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
sqrt64 sticky:seed 4000000000000000 0000000000000000 3ff6a09e667f3bcd 3800 0000 0000 3a20 0020
reciprocal64 sticky:zero 0000000000000000 0000000000000000 7ff0000000000000 3820 3820 3020 3824 0024
reciprocal64 sticky:negative bff0000000000000 0000000000000000 fff8000000000000 3824 3825 3025 3825 0025
liveness rounds 1 opaque boundaries 28 direct branches 0 arithmetic writers 0 defined bits 0 dead defined bits 0
shard 0 Counter({'guest bytes': 962, 'instructions': 386})
TOTAL {'instructions': 386, 'guest bytes': 962} regions 4 helpers 27 sources 3
fused {'opaque CPU access': 24, 'instructions': 113, 'calls': 0, 'returns': 4, 'xmm locals': 0, 'entries': 4}
text bytes 962 functions 28 SHA256 9ce738ee25ba5c73f1c04a146f52acfe07dc5183f9ce3dbbd9312fd79ac8f2e1
native records 12322
clear87 clean:clear 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
reciprocal64 clean:zero 0000000000000000 0000000000000000 7ff0000000000000 3800 3800 3000 3800 0000
reciprocal64 clean:negative bff0000000000000 0000000000000000 fff8000000000000 3800 3800 3000 3800 0000
clear87 sticky:clear 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
sqrt64 sticky:seed 4000000000000000 0000000000000000 3ff6a09e667f3bcd 3800 0000 0000 3800 0000
reciprocal64 sticky:zero 0000000000000000 0000000000000000 7ff0000000000000 3800 3800 3000 3800 0000
reciprocal64 sticky:negative bff0000000000000 0000000000000000 fff8000000000000 3800 3800 3000 3800 0000
native mismatches 11127 result 299 status 11126
{'reciprocal32': 1038, 'sqrt32': 1036, 'load32': 5, 'div32': 1242, 'reverse32': 1242, 'popdiv32': 221, 'revreg32': 221, 'reciprocal64': 1042, 'sqrt64': 1037, 'load64': 5, 'div64': 1245, 'reverse64': 1245, 'popdiv64': 224, 'revreg64': 224, 'wide_sqrt': 7, 'wide_ratio': 6, 'wide_double_div': 6, 'narrow': 1063, 'fast_mix': 14, 'chain_root': 1, 'chain_div': 1, 'fast_root': 1, 'fast_div': 1}
transferred hardware FSW 0020 then zero/negative ['7ff0000000000000 3820 3820 3020 3820 0020', 'fff8000000000000 3820 3820 3020 3820 0020']
chain_root 3200000 20768319 20288505 20360116 20442124 20017861 median_ns/op 6.3625
chain_div 3200000 12881361 12754567 12418768 12902967 12622305 median_ns/op 3.9858
chain_rev 3200000 12789630 12919541 12791833 12939896 12713374 median_ns/op 3.9974
fast_root 3200000 16920123 16909685 16849711 16643717 16781936 median_ns/op 5.2655
fast_div 3200000 6644897 6618054 6400687 6717549 6460534 median_ns/op 2.0681
fast_rev 3200000 6671006 6434412 6334333 6805417 6306679 median_ns/op 2.0108
wasm records 12322
clear87 clean:clear 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
reciprocal64 clean:zero 0000000000000000 0000000000000000 7ff0000000000000 3800 3800 3000 3800 0000
reciprocal64 clean:negative bff0000000000000 0000000000000000 fff8000000000000 3800 3800 3000 3800 0000
clear87 sticky:clear 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
sqrt64 sticky:seed 4000000000000000 0000000000000000 3ff6a09e667f3bcd 3800 0000 0000 3800 0000
reciprocal64 sticky:zero 0000000000000000 0000000000000000 7ff0000000000000 3800 3800 3000 3800 0000
reciprocal64 sticky:negative bff0000000000000 0000000000000000 fff8000000000000 3800 3800 3000 3800 0000
wasm mismatches 11127 result 299 status 11126
{'reciprocal32': 1038, 'sqrt32': 1036, 'load32': 5, 'div32': 1242, 'reverse32': 1242, 'popdiv32': 221, 'revreg32': 221, 'reciprocal64': 1042, 'sqrt64': 1037, 'load64': 5, 'div64': 1245, 'reverse64': 1245, 'popdiv64': 224, 'revreg64': 224, 'wide_sqrt': 7, 'wide_ratio': 6, 'wide_double_div': 6, 'narrow': 1063, 'fast_mix': 14, 'chain_root': 1, 'chain_div': 1, 'fast_root': 1, 'fast_div': 1}
transferred hardware FSW 0020 then zero/negative ['7ff0000000000000 3820 3820 3020 3820 0020', 'fff8000000000000 3820 3820 3020 3820 0020']
chain_root 3200000 19876970 18899044 18607469 18519457 18439321 median_ns/op 5.8148
chain_div 3200000 15832814 14588740 14626506 14592358 14460714 median_ns/op 4.5601
chain_rev 3200000 16669739 15747414 16793294 16927275 15886065 median_ns/op 5.2093
fast_root 3200000 14132709 15661101 14500243 14225595 14261145 median_ns/op 4.4566
fast_div 3200000 7715052 7586047 7407542 7832029 7353016 median_ns/op 2.3706
fast_rev 3200000 7996971 7655354 7109118 7090911 8191059 median_ns/op 2.3923
liveness rounds 1 opaque boundaries 28 direct branches 0 arithmetic writers 0 defined bits 0 dead defined bits 0
shard 0 Counter({'guest bytes': 962, 'instructions': 386})
TOTAL {'instructions': 386, 'guest bytes': 962} regions 4 helpers 27 sources 3
fused {'opaque CPU access': 24, 'instructions': 113, 'calls': 0, 'returns': 4, 'xmm locals': 0, 'entries': 4}
text bytes 962 functions 28 SHA256 9ce738ee25ba5c73f1c04a146f52acfe07dc5183f9ce3dbbd9312fd79ac8f2e1
native records 12322
clear87 clean:clear 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
reciprocal64 clean:zero 0000000000000000 0000000000000000 7ff0000000000000 3800 3800 3000 3804 0004
reciprocal64 clean:negative bff0000000000000 0000000000000000 fff8000000000000 3804 3805 3005 3805 0005
clear87 sticky:clear 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
sqrt64 sticky:seed 4000000000000000 0000000000000000 3ff6a09e667f3bcd 3800 0000 0000 3a20 0020
reciprocal64 sticky:zero 0000000000000000 0000000000000000 7ff0000000000000 3820 3820 3020 3824 0024
reciprocal64 sticky:negative bff0000000000000 0000000000000000 fff8000000000000 3824 3825 3025 3825 0025
native mismatches 0 result 0 status 0
{}
transferred hardware FSW 0020 then zero/negative ['7ff0000000000000 3820 3820 3020 3824 0024', 'fff8000000000000 3824 3825 3025 3825 0025']
chain_root 3200000 53526049 52961526 53827747 53242019 52821169 median_ns/op 16.6381
chain_div 3200000 107480907 108739646 108446740 107404123 106662352 median_ns/op 33.5878
chain_rev 3200000 109326980 106304483 107878730 108161288 107857184 median_ns/op 33.7121
fast_root 3200000 52240549 52646360 51992600 52901645 52328936 median_ns/op 16.3528
fast_div 3200000 102168872 102336836 102838082 103903252 102446993 median_ns/op 32.0147
fast_rev 3200000 102619024 100252306 103748891 101138187 101449515 median_ns/op 31.703
wasm records 12322
clear87 clean:clear 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
reciprocal64 clean:zero 0000000000000000 0000000000000000 7ff0000000000000 3800 3800 3000 3804 0004
reciprocal64 clean:negative bff0000000000000 0000000000000000 fff8000000000000 3804 3805 3005 3805 0005
clear87 sticky:clear 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
sqrt64 sticky:seed 4000000000000000 0000000000000000 3ff6a09e667f3bcd 3800 0000 0000 3a20 0020
reciprocal64 sticky:zero 0000000000000000 0000000000000000 7ff0000000000000 3820 3820 3020 3824 0024
reciprocal64 sticky:negative bff0000000000000 0000000000000000 fff8000000000000 3824 3825 3025 3825 0025
wasm mismatches 0 result 0 status 0
{}
transferred hardware FSW 0020 then zero/negative ['7ff0000000000000 3820 3820 3020 3824 0024', 'fff8000000000000 3824 3825 3025 3825 0025']
chain_root 3200000 43261078 40620391 41031180 42253551 42097934 median_ns/op 13.1556
chain_div 3200000 101853578 102065598 100799417 100945398 101110659 median_ns/op 31.5971
chain_rev 3200000 101815758 100316990 100527810 100511225 102741660 median_ns/op 31.4149
fast_root 3200000 42078420 42253032 42106673 42288576 41382106 median_ns/op 13.1583
fast_div 3200000 94647263 94087232 94710824 94949899 94373943 median_ns/op 29.5773
fast_rev 3200000 94724096 92174556 93493214 91576824 92782941 median_ns/op 28.9947
c0cf9b13a31104517711fe53715dcc00a3c9df7f275826def4f3db598fcdf07b  .bench/x87/hardware/oracle.txt
c0cf9b13a31104517711fe53715dcc00a3c9df7f275826def4f3db598fcdf07b  .bench/x87/after/native.txt
c0cf9b13a31104517711fe53715dcc00a3c9df7f275826def4f3db598fcdf07b  .bench/x87/after/wasm.txt
model name	: 11th Gen Intel(R) Core(TM) i5-1135G7 @ 2.40GHz
v24.22.3
clang version 21.1.8 (Fedora 21.1.8-6.fc43)
08049e36 <reset87>:
 8049e36:	db e3                	fninit
 8049e38:	d9 28                	fldcw  WORD PTR [eax]
 8049e3a:	db e2                	fnclex
 8049e3c:	d9 7a 08             	fnstcw WORD PTR [edx+0x8]
 8049e3f:	dd 7a 10             	fnstsw WORD PTR [edx+0x10]
 8049e42:	c3                   	ret

08049ef2 <div64>:
 8049ef2:	dd 00                	fld    QWORD PTR [eax]
 8049ef4:	dd 7a 08             	fnstsw WORD PTR [edx+0x8]
 8049ef7:	dc 70 08             	fdiv   QWORD PTR [eax+0x8]
 8049efa:	dd 7a 0e             	fnstsw WORD PTR [edx+0xe]
 8049efd:	dd 1a                	fstp   QWORD PTR [edx]
 8049eff:	dd 7a 10             	fnstsw WORD PTR [edx+0x10]
 8049f02:	c3                   	ret

08049f03 <reverse64>:
 8049f03:	dd 00                	fld    QWORD PTR [eax]
 8049f05:	dd 7a 08             	fnstsw WORD PTR [edx+0x8]
 8049f08:	dc 78 08             	fdivr  QWORD PTR [eax+0x8]
 8049f0b:	dd 7a 0e             	fnstsw WORD PTR [edx+0xe]
 8049f0e:	dd 1a                	fstp   QWORD PTR [edx]
 8049f10:	dd 7a 10             	fnstsw WORD PTR [edx+0x10]
 8049f13:	c3                   	ret

08049f14 <reciprocal64>:
 8049f14:	dd 00                	fld    QWORD PTR [eax]
 8049f16:	dd 7a 08             	fnstsw WORD PTR [edx+0x8]
 8049f19:	d9 fa                	fsqrt
 8049f1b:	dd 7a 0a             	fnstsw WORD PTR [edx+0xa]
 8049f1e:	d9 e8                	fld1
 8049f20:	dd 7a 0c             	fnstsw WORD PTR [edx+0xc]
 8049f23:	de f1                	fdivrp st(1),st
 8049f25:	dd 7a 0e             	fnstsw WORD PTR [edx+0xe]
 8049f28:	dd 1a                	fstp   QWORD PTR [edx]
 8049f2a:	dd 7a 10             	fnstsw WORD PTR [edx+0x10]
 8049f2d:	c3                   	ret

wide_ratio large/denormal 7fefffffffffffff 0000000000000001 3ff0000000000000 3800 3802 3002 3802 0002
wide_double_div large/denormal 7fefffffffffffff 0000000000000001 7ff0000000000000 3800 3802 0000 3802 022a
narrow normal_0_0 380fffffe0000000 0000000000000000 0000000000800000 3800 0000 0000 3800 0230
narrow tininess_-1_0 380fffffefffffff 0000000000000000 0000000000800000 3800 0000 0000 3800 0230
narrow tininess_-1_1 b80fffffefffffff 0000000000000000 0000000080800000 3800 0000 0000 3800 0230
narrow tininess_0_0 380ffffff0000000 0000000000000000 0000000000800000 3800 0000 0000 3800 0220
narrow tininess_0_1 b80ffffff0000000 0000000000000000 0000000080800000 3800 0000 0000 3800 0220
narrow tininess_1_0 380ffffff0000001 0000000000000000 0000000000800000 3800 0000 0000 3800 0220
narrow tininess_1_1 b80ffffff0000001 0000000000000000 0000000080800000 3800 0000 0000 3800 0220
clear87 final:after 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
```

## Standalone x87 status optimization

**PASS on the 32-operation standalone chains.** All 12 PE-set medians were within 1.5× the corresponding pre-fix median. The largest ratio was 1.1385× for native generic FDIV. No application image, loader, application-generated code or profile was used. The generator and thread layout changed, so earlier application verification cannot cover this version.

The CW 027F tests compared every result bit and all 16 bits of each observed status word with real i386 hardware. Both lifts matched the 12,322 original records and 786 additional checkpoints per target. The additional checks include reset and seed calls. Two guest threads alternate inside one executable or Wasm instance while both have a pending square root. Each is compared with an independent hardware sequence. This checks isolation across context switches without requiring simultaneous host execution.

The generator keeps pending operands, rounded result and operation in the guest Thread. It skips the exactness check when PE is sticky. Otherwise a trailing-zero test and, when necessary, an integer multiplication check equality. FNSTSW, FNSTENV and FSAVE resolve pending direction via a full significand product. An intervening operation that replaces C1 discards the old record. FNCLEX clears PE but preserves C1 as measured on hardware. FINIT and FSAVE reset the state. The environment tests cover status and reset behavior in the 32-bit format. The flat model writes zeros for untracked pointers, selectors and opcode. No claim of a complete restorable environment, other precision modes or unmasked exception delivery.

Normal operands use direct binary64 operations with a scaled fallback for exceptional values and extended exponents. In straight-line runs of repeated operations on ST(0), a conservative exponent bound permits retaining the intermediate in a local after PE is set. Each memory operand is still read separately. An exceptional operand switches to scalar handling using that read. Interior PCs remain available in the generic switch. Fused leaves containing only a whitelist of x87 operations avoid redundant integer register saves across cold helpers. No benchmark PCs, inputs or names enter the generator.

### Gate medians in ns/op

The reference is the original pre-correction timing recorded at 1277184. The same 962 bytes were lifted for both targets. PE-set runs use the original operands 2 and 3 after a separate inexact square root. PE-clear runs use exact chains throughout, with sqrt(1), repeated division of 2 by 2, and reverse division alternating between 2 and 1.5. Thus the clear column includes a different data-dependent arithmetic cost for FSQRT and FDIV. The harness verifies the final FSW after warm-up and after each timed sample. Generic chains read status before the store and after popping. Fused chains store and pop before observation. These are amortized chain costs. An isolated operation followed by an immediate status read cannot amortize C1 this way.

| Target | Path | Op | Pre-fix | PE set | Ratio | PE clear |
|---|---|---|---:|---:|---:|---:|
| native | generic | FSQRT | 6.3625 | 5.3726 | 0.8444 | 8.6443 |
| native | generic | FDIV | 3.9858 | 4.5378 | 1.1385 | 12.4194 |
| native | generic | FDIVR | 3.9974 | 4.3500 | 1.0882 | 15.0416 |
| native | fused | FSQRT | 5.2655 | 2.2924 | 0.4354 | 8.4490 |
| native | fused | FDIV | 2.0681 | 2.1900 | 1.0589 | 12.1158 |
| native | fused | FDIVR | 2.0108 | 2.0943 | 1.0415 | 11.9597 |
| wasm | generic | FSQRT | 5.8148 | 4.0021 | 0.6883 | 6.7418 |
| wasm | generic | FDIV | 4.5601 | 4.2776 | 0.9381 | 17.3655 |
| wasm | generic | FDIVR | 5.2093 | 4.2793 | 0.8215 | 17.7164 |
| wasm | fused | FSQRT | 4.4566 | 2.3271 | 0.5222 | 6.7037 |
| wasm | fused | FDIV | 2.3706 | 2.5619 | 1.0807 | 17.1334 |
| wasm | fused | FDIVR | 2.3923 | 2.4614 | 1.0289 | 17.2989 |

### Eager cost breakdown in ns/op

Four independently compiled variants of the eager helpers from 1277184 add one group at a time. The first column includes result classification, extended exponent handling, calls and measurement plumbing. The remaining columns are differences of successive medians. IE/ZE/DE covers exception reporting in arithmetic. Loading a denormal into ST(0) is separate. PE and C1 share the product in the eager code. Negative increments reflect timing variation and changes in generated code, so the small differences cannot establish a positive isolated cost.

| Target | Op | Result | + IE/ZE/DE | + PE | + C1 | All |
|---|---|---:|---:|---:|---:|---:|
| native | FSQRT | 7.6925 | -0.3031 | +6.5283 | +1.7233 | 15.6409 |
| native | FDIV | 18.8571 | -0.2962 | +9.3573 | +0.5075 | 28.4257 |
| native | FDIVR | 19.3407 | -0.9326 | +9.9595 | -0.0775 | 28.2901 |
| wasm | FSQRT | 9.0139 | -0.1150 | +2.9530 | +0.1628 | 12.0148 |
| wasm | FDIV | 25.6730 | +0.3591 | +1.7877 | +0.2293 | 28.0491 |
| wasm | FDIVR | 25.8894 | -0.0940 | +4.0257 | -0.8549 | 28.9661 |

### Reproduction and raw output

Run from the workspace root with the same multilib sysroot, MIT tools and Wasm SDK as the standalone correction. The cost probes rotate variant order, use 16 operand pairs and consume result bits, exponent and FSW in a checksum. The low 12 bits expose the OR of reported flags. The harness checks each expected flag union and cross-target checksum. Separate object files without LTO keep the arithmetic visible to the caller. Each cost row contains a checksum and seven elapsed ns samples for 524,288 operations each. Each gate row contains the FSW and five elapsed ns samples for 3,200,000 operations each after 20,000 warm-up chains. Timings are pinned to CPU 3. The native generic PE-clear FDIVR samples varied considerably. All were retained.

```sh
bash measure/x87/status.sh > .bench/x87/status.log 2>&1
cat .bench/x87/status.log
```

```text
native sqrt result c1964000 4208054 3880648 3879962 4033064 4446228 4132963 3895647 ns/op 7.6925 delta +7.6925
native sqrt IE/ZE/DE a8246001 4500595 3817274 3996784 3874171 4085643 3870577 3847147 ns/op 7.3894 delta -0.3031
native sqrt PE 52060021 6994545 7423421 7087975 7296864 7398321 6835397 7403308 ns/op 13.9177 delta +6.5283
native sqrt C1 f8b49221 8568547 7939926 8522507 8200359 7901118 8392530 7984176 ns/op 15.6409 delta +1.7233
native div result a1ab2000 9160323 9886542 12197267 9920872 9938330 9029036 9698434 ns/op 18.8571 delta +18.8571
native div IE/ZE/DE 844db007 9830212 9419136 10905922 9731272 9421692 9555997 13650797 ns/op 18.5609 delta -0.2962
native div PE 77d23027 14443303 14340234 14533495 14679231 14825879 14637189 15791067 ns/op 27.9182 delta +9.3573
native div C1 a9adb227 14903267 15167778 14539705 14719072 14848919 17263378 15750521 ns/op 28.4257 delta +0.5075
native rev result 1d061000 10336928 10403299 9523198 9237477 10140090 10643787 9803922 ns/op 19.3407 delta +19.3407
native rev IE/ZE/DE 96f50007 9651157 9595898 9341126 9887958 9527792 10217092 10832402 ns/op 18.4081 delta -0.9326
native rev PE e5e23027 14753588 15175592 14429142 14750463 14872790 15520834 15665964 ns/op 28.3676 delta +9.9595
native rev C1 37f1a227 14922515 14685223 14832144 14529545 15155940 14691221 15041067 ns/op 28.2901 delta -0.0775
wasm sqrt result c1964000 4774657 6187411 4725859 4709992 4708712 4765157 4705810 ns/op 9.0139 delta +9.0139
wasm sqrt IE/ZE/DE a8246001 6106830 4809805 4658208 4665589 4663129 4779026 4656660 ns/op 8.8989 delta -0.1150
wasm sqrt PE 52060021 6540729 6327974 5939898 6021265 5947034 6213833 6611378 ns/op 11.8519 delta +2.9530
wasm sqrt C1 f8b49221 6913077 7528612 6938890 6243505 6205095 6287885 6299203 ns/op 12.0148 delta +0.1628
wasm div result a1ab2000 14368858 14220454 13731298 13060787 13002599 13460062 13382909 ns/op 25.6730 delta +25.6730
wasm div IE/ZE/DE 844db007 14653532 14155219 13648339 13771263 13092167 13259827 13217931 ns/op 26.0321 delta +0.3591
wasm div PE 77d23027 16327359 15509638 15239139 14585432 14420736 14429652 14585614 ns/op 27.8199 delta +1.7877
wasm div C1 a9adb227 16503118 15920912 15360343 14615246 14574995 14705808 14556019 ns/op 28.0491 delta +0.2293
wasm rev result 1d061000 14796404 13873286 13573523 13138006 13078837 13132935 13584968 ns/op 25.8894 delta +25.8894
wasm rev IE/ZE/DE 96f50007 14883806 13987123 14049908 13246375 13191635 13504647 13524229 ns/op 25.7954 delta -0.0940
wasm rev PE e5e23027 16814353 16459364 15634829 14896044 14885915 15735568 14941029 ns/op 29.8211 delta +4.0257
wasm rev C1 37f1a227 16787675 16242406 15186596 14829079 14870796 15563952 14794781 ns/op 28.9661 delta -0.8549
text bytes 962 functions 28 SHA256 9ce738ee25ba5c73f1c04a146f52acfe07dc5183f9ce3dbbd9312fd79ac8f2e1
linked ELF32 bytes identical, no SSE in probes
oracle records 12322
clear87 clean:clear 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
reciprocal64 clean:zero 0000000000000000 0000000000000000 7ff0000000000000 3800 3800 3000 3804 0004
reciprocal64 clean:negative bff0000000000000 0000000000000000 fff8000000000000 3804 3805 3005 3805 0005
clear87 sticky:clear 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
sqrt64 sticky:seed 4000000000000000 0000000000000000 3ff6a09e667f3bcd 3800 0000 0000 3a20 0020
reciprocal64 sticky:zero 0000000000000000 0000000000000000 7ff0000000000000 3820 3820 3020 3824 0024
reciprocal64 sticky:negative bff0000000000000 0000000000000000 fff8000000000000 3824 3825 3025 3825 0025
text bytes 1136 functions 37 SHA256 cba7896cdcaefff765f4cc175634eed95a2420299941975aab40e5e0cf003717
linked ELF32 bytes identical, no SSE in probes
liveness rounds 1 opaque boundaries 28 direct branches 0 arithmetic writers 0 defined bits 0 dead defined bits 0
shard 0 Counter({'guest bytes': 962, 'instructions': 386})
TOTAL {'instructions': 386, 'guest bytes': 962} regions 4 helpers 27 sources 3
fused {'opaque CPU access': 24, 'instructions': 113, 'calls': 0, 'returns': 4, 'xmm locals': 0, 'grouped fused': 96, 'grouped router': 192, 'entries': 4}
text bytes 962 functions 28 SHA256 9ce738ee25ba5c73f1c04a146f52acfe07dc5183f9ce3dbbd9312fd79ac8f2e1
native records 12322
clear87 clean:clear 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
reciprocal64 clean:zero 0000000000000000 0000000000000000 7ff0000000000000 3800 3800 3000 3804 0004
reciprocal64 clean:negative bff0000000000000 0000000000000000 fff8000000000000 3804 3805 3005 3805 0005
clear87 sticky:clear 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
sqrt64 sticky:seed 4000000000000000 0000000000000000 3ff6a09e667f3bcd 3800 0000 0000 3a20 0020
reciprocal64 sticky:zero 0000000000000000 0000000000000000 7ff0000000000000 3820 3820 3020 3824 0024
reciprocal64 sticky:negative bff0000000000000 0000000000000000 fff8000000000000 3824 3825 3025 3825 0025
native mismatches 0 result 0 status 0
{}
transferred hardware FSW 0020 then zero/negative ['7ff0000000000000 3820 3820 3020 3824 0024', 'fff8000000000000 3824 3825 3025 3825 0025']
wasm records 12322
clear87 clean:clear 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
reciprocal64 clean:zero 0000000000000000 0000000000000000 7ff0000000000000 3800 3800 3000 3804 0004
reciprocal64 clean:negative bff0000000000000 0000000000000000 fff8000000000000 3804 3805 3005 3805 0005
clear87 sticky:clear 0000000000000000 0000000000000000 0000000000000000 0000 0000 0000 0000 0000
sqrt64 sticky:seed 4000000000000000 0000000000000000 3ff6a09e667f3bcd 3800 0000 0000 3a20 0020
reciprocal64 sticky:zero 0000000000000000 0000000000000000 7ff0000000000000 3820 3820 3020 3824 0024
reciprocal64 sticky:negative bff0000000000000 0000000000000000 fff8000000000000 3824 3825 3025 3825 0025
wasm mismatches 0 result 0 status 0
{}
transferred hardware FSW 0020 then zero/negative ['7ff0000000000000 3820 3820 3020 3824 0024', 'fff8000000000000 3824 3825 3025 3825 0025']
liveness rounds 1 opaque boundaries 37 direct branches 0 arithmetic writers 0 defined bits 0 dead defined bits 0
shard 0 Counter({'guest bytes': 1136, 'instructions': 459})
TOTAL {'instructions': 459, 'guest bytes': 1136} regions 5 helpers 35 sources 3
fused {'opaque CPU access': 30, 'instructions': 116, 'calls': 0, 'returns': 5, 'xmm locals': 0, 'grouped fused': 96, 'control state': 2, 'grouped router': 192, 'entries': 5}
text bytes 1136 functions 37 SHA256 cba7896cdcaefff765f4cc175634eed95a2420299941975aab40e5e0cf003717
c0cf9b13a31104517711fe53715dcc00a3c9df7f275826def4f3db598fcdf07b  .bench/x87/hardware/oracle.txt
c0cf9b13a31104517711fe53715dcc00a3c9df7f275826def4f3db598fcdf07b  .bench/x87/after/native.txt
c0cf9b13a31104517711fe53715dcc00a3c9df7f275826def4f3db598fcdf07b  .bench/x87/after/wasm.txt
recompute 3fe5f889985a339a 3a20 3a00 3a20 3a20 0020
clear_pending 3fde2b7dddfefa67 3a00 0000 0000 3a20 0020
env 3ff6a09e667f3bcd 3a20 3a20 0000 3a20 0020
save 0000000000000000 3820 037f 0000 0000 0000
initialize 0000000000000000 037f 0000 0000 0000 0000
thread 0 3ff6a09e667f3bcd 3a20 0000 0000 3a20 0020
thread 1 3ffbb67ae8584caa 3820 0000 0000 3820 0020
native checkpoints 786 mismatches 0
wasm checkpoints 786 mismatches 0
native chain_root 0020 17744191 17384585 17192451 16922662 17060178 ns/op 5.3726 ref 6.3625 ratio 0.8444 PASS
native chain_div 0020 14504062 14714425 14520932 14726376 14354778 ns/op 4.5378 ref 3.9858 ratio 1.1385 PASS
native chain_rev 0020 14007442 14054839 13919995 13754227 13711295 ns/op 4.3500 ref 3.9974 ratio 1.0882 PASS
native fast_root 0020 7327391 7335622 7374807 7326838 7405809 ns/op 2.2924 ref 5.2655 ratio 0.4354 PASS
native fast_div 0020 6771532 6827273 7332823 7342936 7007859 ns/op 2.1900 ref 2.0681 ratio 1.0589 PASS
native fast_rev 0020 7245639 6670915 6830385 6701875 6555196 ns/op 2.0943 ref 2.0108 ratio 1.0415 PASS
native chain_root 0000 27590105 28479767 27661638 27977092 27130880 ns/op 8.6443
native chain_div 0000 39742043 39715068 39847005 40150009 39062607 ns/op 12.4194
native chain_rev 0000 38908241 38825828 54711440 72823165 48133236 ns/op 15.0416
native fast_root 0000 27577204 27036886 26534543 28202420 26794305 ns/op 8.4490
native fast_div 0000 45367925 38398504 39002713 38770691 37450703 ns/op 12.1158
native fast_rev 0000 37367134 39054125 38270982 38185221 38585343 ns/op 11.9597
wasm chain_root 0020 16812822 13467554 12806730 12445649 12380499 ns/op 4.0021 ref 5.8148 ratio 0.6883 PASS
wasm chain_div 0020 13656996 13688471 13669658 13749402 13979843 ns/op 4.2776 ref 4.5601 ratio 0.9381 PASS
wasm chain_rev 0020 14109543 13693743 13772816 13499482 13450368 ns/op 4.2793 ref 5.2093 ratio 0.8215 PASS
wasm fast_root 0020 8617684 7529205 7433182 7420734 7446723 ns/op 2.3271 ref 4.4566 ratio 0.5222 PASS
wasm fast_div 0020 8207562 8529191 8197921 8110058 8131892 ns/op 2.5619 ref 2.3706 ratio 1.0807 PASS
wasm fast_rev 0020 7868887 7882913 7960219 7864368 7876371 ns/op 2.4614 ref 2.3923 ratio 1.0289 PASS
wasm chain_root 0000 21680013 21709129 21439107 21573824 21422556 ns/op 6.7418
wasm chain_div 0000 57201433 56778117 55529954 55569709 55340884 ns/op 17.3655
wasm chain_rev 0000 57613251 56520026 56552331 56692473 57685337 ns/op 17.7164
wasm fast_root 0000 22755022 21197008 21114234 21530510 21451715 ns/op 6.7037
wasm fast_div 0000 54826985 55763132 54488126 55155237 54726317 ns/op 17.1334
wasm fast_rev 0000 55356405 55667026 56425880 55008802 53537484 ns/op 17.2989
PE set gate PASS
```

## Standalone x87 precision and rounding modes

**All 12 masked combinations passed the standalone matrix.** The hardware oracle, i386 lift and Node Wasm lift agreed on all result bits and full observed status words. Each lift matched 303,780 matrix records including resets, 12,322 original records and 786 prior status checkpoints. No application image, loader or application-derived lifts were used. This generator change requires fresh verification for any other workload.

Each starting control word has 11,277 sequences and 25,315 records. The hand-written x87 probes cover arithmetic, reversed and popping forms, register and memory inputs, signed integer and float conversions, cancellation, ties, double rounding, zeros, infinities, NaNs, subnormal inputs, and overflow and gradual underflow at storage and extended exponent limits. Ten-byte stores expose all 64 significand bits and the sign and exponent. FLDCW switches between all 144 ordered pairs with a live stack value. Two interleaved guest contexts in a single instance resume with different control words, checked against separate hardware sequences. This tests context isolation without simultaneous host execution.

The shared integer implementation uses Clang's unsigned 128-bit _BitInt for intermediates, retaining a sticky bit through alignment, multiplication, restoring division and integer square root. One rounding step uses the destination precision and rounding direction. An x87 stack slot retains the extended exponent and low 11 significand bits across control changes. The existing 027F normal division and square-root paths keep their original mode checks. The initial matrix caught an extra DE on negative extended subnormal square roots. Hardware gives invalid operation priority and the implementation now matches.

### Unsupported inputs and traps

No requested PC × RC pair is excluded for the tested instructions with exceptions masked. The following inputs explicitly trap.

* Reserved PC 01 with nearest, down, up or zero rounding (017F, 057F, 097F, 0D7F).
* FLDCW with any exception unmasked. Each of the six mask bits was cleared individually in each of the twelve modes.
* Ten-byte FLD with an inconsistent integer bit and exponent (including pseudo-denormal, unnormal and pseudo-infinity), signaling NaN, or NaN payload requiring the extra 11 low bits. Binary32 and binary64 signaling NaNs are included in the hardware comparisons.

All 81 negative tests per target checked SIGILL or Wasm unreachable in a fresh process. The previously documented exclusions for unrelated x87 instructions, unmodeled environment fields and 16-bit environment saves remain. Legacy double-only consumers trap on values requiring the extended representation.

### Mode timings in ns/op

Each entry is the median of five elapsed times for 4,096 calls of 32 operations after 2,048 warm-up calls. Generic probes use 2.5 and 3 for arithmetic, 1 + 2⁻²⁴ for FST m32real and 2.5 for FIST m32int. A separate inexact root seeds PE. The timing harness compares final status against hardware, including C1 from rounding on a store. The first timing harness assumed 0020 after the seed in all modes. An extended result can round upward on storage, so the matrix measurements below use the actual hardware FSW instead. The software division and root in the other 11 modes are considerably slower than 027F.

| Target | CW | Bits | Rounding | FADD | FSUB | FMUL | FDIV | FDIVR | FSQRT | FST | FIST |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| native | 007F | 24 | nearest even | 44.000 | 44.151 | 39.636 | 158.477 | 161.850 | 380.148 | 24.899 | 14.519 |
| native | 047F | 24 | down | 45.451 | 44.581 | 39.631 | 161.756 | 161.008 | 370.828 | 24.151 | 15.313 |
| native | 087F | 24 | up | 45.176 | 45.231 | 40.052 | 158.632 | 157.246 | 370.197 | 23.382 | 14.455 |
| native | 0C7F | 24 | zero | 43.587 | 44.375 | 40.973 | 158.134 | 157.303 | 366.924 | 23.674 | 14.671 |
| native | 027F | 53 | nearest even | 44.030 | 43.907 | 40.906 | 4.496 | 4.361 | 5.158 | 25.914 | 13.836 |
| native | 067F | 53 | down | 43.482 | 44.523 | 42.300 | 161.619 | 159.544 | 375.054 | 23.464 | 14.367 |
| native | 0A7F | 53 | up | 43.486 | 43.659 | 39.129 | 156.240 | 161.225 | 394.749 | 23.875 | 13.322 |
| native | 0E7F | 53 | zero | 46.220 | 45.636 | 41.226 | 164.252 | 162.085 | 384.217 | 24.655 | 14.949 |
| native | 037F | 64 | nearest even | 46.476 | 46.048 | 42.478 | 164.972 | 183.067 | 391.943 | 24.698 | 14.312 |
| native | 077F | 64 | down | 43.437 | 43.538 | 40.220 | 161.243 | 158.413 | 369.653 | 23.411 | 14.436 |
| native | 0B7F | 64 | up | 44.479 | 45.037 | 41.720 | 160.458 | 161.228 | 374.334 | 23.532 | 14.404 |
| native | 0F7F | 64 | zero | 44.587 | 44.006 | 40.311 | 157.161 | 155.915 | 370.918 | 25.351 | 15.252 |
| wasm | 007F | 24 | nearest even | 52.259 | 57.081 | 46.726 | 176.150 | 174.859 | 321.185 | 24.001 | 13.466 |
| wasm | 047F | 24 | down | 53.014 | 57.402 | 46.494 | 177.216 | 174.353 | 295.496 | 22.348 | 12.690 |
| wasm | 087F | 24 | up | 51.437 | 54.043 | 45.484 | 170.204 | 170.469 | 289.557 | 22.069 | 12.274 |
| wasm | 0C7F | 24 | zero | 50.201 | 53.991 | 45.299 | 173.105 | 172.558 | 295.743 | 22.632 | 12.559 |
| wasm | 027F | 53 | nearest even | 50.705 | 54.578 | 46.758 | 4.306 | 4.308 | 4.770 | 22.980 | 14.236 |
| wasm | 067F | 53 | down | 50.929 | 56.681 | 45.462 | 169.705 | 168.825 | 289.890 | 21.930 | 12.154 |
| wasm | 0A7F | 53 | up | 50.818 | 56.495 | 46.941 | 171.638 | 175.364 | 298.713 | 24.214 | 12.430 |
| wasm | 0E7F | 53 | zero | 51.324 | 56.232 | 48.913 | 174.651 | 173.075 | 299.111 | 23.839 | 13.191 |
| wasm | 037F | 64 | nearest even | 49.233 | 53.212 | 44.620 | 170.254 | 166.025 | 299.777 | 22.693 | 13.703 |
| wasm | 077F | 64 | down | 49.104 | 50.882 | 45.602 | 170.443 | 165.452 | 301.157 | 23.490 | 12.214 |
| wasm | 0B7F | 64 | up | 48.612 | 51.942 | 46.297 | 172.383 | 170.829 | 302.129 | 23.994 | 12.264 |
| wasm | 0F7F | 64 | zero | 53.175 | 52.697 | 47.096 | 180.831 | 177.088 | 293.163 | 23.861 | 12.720 |

### 027F comparison with 5ac70aa

The standalone reference was rebuilt from commit 5ac70aa. Native and Wasm binaries matched the saved reference binaries byte for byte. The comparison uses that commit's original 962-byte suite, including generic and fused FDIV, FDIVR and FSQRT with PE both set and clear. It has no comparable historical timing for the newly tested add, subtract, multiply and store probes. The 10% expectation is interpreted as a maximum slowdown. All 24 paired medians passed, with the largest new/reference ratio 0.9931×. Some improvements exceeded 10%.

CPU 3, four rounds with alternating order, 20,000 warm-up chains and five samples per round per build. Each sample is 3,200,000 operations. Columns below give CW, target, path and operation, PE, reference ns/op, new ns/op and ratio. The generic path is labeled chain and fused is labeled fast. Input values follow the earlier PE comparison. The separate mode matrix above uses a different input and sample size.

```text
027f native chain_root set 5.3585 5.2327 0.9765x ok
027f native chain_div set 4.5334 4.3976 0.9701x ok
027f native chain_rev set 4.3188 4.2438 0.9826x ok
027f native fast_root set 2.3252 1.6050 0.6902x ok
027f native fast_div set 2.1388 2.0877 0.9761x ok
027f native fast_rev set 2.0730 2.0466 0.9873x ok
027f native chain_root clear 8.8179 8.4763 0.9613x ok
027f native chain_div clear 12.5381 12.2282 0.9753x ok
027f native chain_rev clear 12.6044 12.1692 0.9655x ok
027f native fast_root clear 8.4920 8.0614 0.9493x ok
027f native fast_div clear 12.2764 11.3469 0.9243x ok
027f native fast_rev clear 12.1910 11.3903 0.9343x ok
027f wasm chain_root set 3.8432 2.8423 0.7396x ok
027f wasm chain_div set 4.2710 4.2414 0.9931x ok
027f wasm chain_rev set 4.2642 4.2062 0.9864x ok
027f wasm fast_root set 2.3372 2.2886 0.9792x ok
027f wasm fast_div set 2.5298 2.5112 0.9926x ok
027f wasm fast_rev set 2.4572 2.4270 0.9877x ok
027f wasm chain_root clear 6.6902 6.0429 0.9032x ok
027f wasm chain_div clear 17.3096 8.7882 0.5077x ok
027f wasm chain_rev clear 17.1953 8.7069 0.5064x ok
027f wasm fast_root clear 6.4466 5.8152 0.9021x ok
027f wasm fast_div clear 16.7751 8.1757 0.4874x ok
027f wasm fast_rev clear 17.0360 8.1528 0.4786x ok
```

### Reproduction and evidence

Run from the workspace root with the existing standalone toolchain and i386 execution support. The runner assembles the probes, verifies linked bytes, checks both lifts, tests traps, rebuilds the reference and records raw elapsed nanoseconds. Full per-record traces stay under .bench/x87/modes.

```sh
bash measure/x87/modes.sh
cat .bench/x87/modes/{compare,matrix}.ns
```

<details>
<summary>Hardware trace hashes, comparisons and raw timing samples</summary>

```text
text bytes 962 functions 28 SHA256 9ce738ee25ba5c73f1c04a146f52acfe07dc5183f9ce3dbbd9312fd79ac8f2e1
linked ELF32 bytes identical, no SSE in probes
oracle records 12322
text bytes 1136 functions 37 SHA256 cba7896cdcaefff765f4cc175634eed95a2420299941975aab40e5e0cf003717
linked ELF32 bytes identical, no SSE in probes
text bytes 2237 functions 85 SHA256 6e4e169c29b23472479fd824148788afaeec0a94cc08b8d7ae2caa4453e3dc48
linked ELF32 bytes identical, no SSE in probes
text bytes 962 functions 28 SHA256 9ce738ee25ba5c73f1c04a146f52acfe07dc5183f9ce3dbbd9312fd79ac8f2e1
native records 12322
native mismatches 0 result 0 status 0
wasm records 12322
wasm mismatches 0 result 0 status 0
text bytes 1136 functions 37 SHA256 cba7896cdcaefff765f4cc175634eed95a2420299941975aab40e5e0cf003717
text bytes 2237 functions 85 SHA256 6e4e169c29b23472479fd824148788afaeec0a94cc08b8d7ae2caa4453e3dc48
native checkpoints 786 mismatches 0
wasm checkpoints 786 mismatches 0
007f 11277 sequences 25315 records 078f04f190b9e85561ed5b72d061998a90930f33a427f9a7215b29d995069da4
047f 11277 sequences 25315 records 0dfd1bbc992bfef42c8ba757d1f4865943a46de232375525095fda9e350bac8c
087f 11277 sequences 25315 records 48abd542ca04d61c98f58d8fb33fa5c82cb62e72845b2d753373b997317aed2e
0c7f 11277 sequences 25315 records 8cc4bffd2ca80e88b5ef07bc5e089b13ea61062e961a74b6ec0f364867ab5c81
027f 11277 sequences 25315 records 2d1cf8bd73945f57e89fd4aa91a0c5266f32795be273d051f1000b2989bb7ed9
067f 11277 sequences 25315 records dd52df6ae5c688bcfc67be70b7965182ac5ce3890cf1e942c70d73d5e9a8aa4b
0a7f 11277 sequences 25315 records bf5ad1ca56f57e854f908b239f5df81c94f02df3fe973c40b4c35f9fc74ed154
0e7f 11277 sequences 25315 records 12770435d494a47c403ce98f47be25f3aac626443186e5103e93e1e328ac4d6d
037f 11277 sequences 25315 records e9dad63bfcb70d1a1573411bb36379dbb596a8208119b3921ace9b998503d105
077f 11277 sequences 25315 records 5eb91c9baf2f8632c4f1b44c1627b345d7462c97ec1e25079128e0d0efd8c831
0b7f 11277 sequences 25315 records 4712abe30b3a10a3a3820b6dba9be95d469458bc19dc68782b5bae9cc674ca93
0f7f 11277 sequences 25315 records 6685e221e9028ff677dd2fe1897ff15bb143acd43f4fced6698f48d1d1178403
native 007f 25315 records 0 mismatches {}
native 047f 25315 records 0 mismatches {}
native 087f 25315 records 0 mismatches {}
native 0c7f 25315 records 0 mismatches {}
native 027f 25315 records 0 mismatches {}
native 067f 25315 records 0 mismatches {}
native 0a7f 25315 records 0 mismatches {}
native 0e7f 25315 records 0 mismatches {}
native 037f 25315 records 0 mismatches {}
native 077f 25315 records 0 mismatches {}
native 0b7f 25315 records 0 mismatches {}
native 0f7f 25315 records 0 mismatches {}
wasm 007f 25315 records 0 mismatches {}
wasm 047f 25315 records 0 mismatches {}
wasm 087f 25315 records 0 mismatches {}
wasm 0c7f 25315 records 0 mismatches {}
wasm 027f 25315 records 0 mismatches {}
wasm 067f 25315 records 0 mismatches {}
wasm 0a7f 25315 records 0 mismatches {}
wasm 0e7f 25315 records 0 mismatches {}
wasm 037f 25315 records 0 mismatches {}
wasm 077f 25315 records 0 mismatches {}
wasm 0b7f 25315 records 0 mismatches {}
wasm 0f7f 25315 records 0 mismatches {}
native 81 expected traps verified, reserved PC 4 unmasked 72 tbyte 5
wasm 81 expected traps verified, reserved PC 4 unmasked 72 tbyte 5
170fde7219232d376a8cd0d6e1bb992b2e3853edb16760eaab74e98f4ed2f739  .bench/x87/reference/test
541a25223e2db330b2e0601c611aa3af9ed9e4204ec04e79683a6ade565ad3d4  .bench/x87/reference/test.wasm
44390ac080ee09fc10af5a18cff81a261ef2f7d556c753625879e62ba5018f71  .bench/x87/after/test
0c3c572ceb802878202a1eec93d3228e2e6ac34feddefcf6f542840b50212d97  .bench/x87/after/test.wasm
target round build CW(decimal) chain PE-set 5 elapsed ns samples
native 0 reference 639 chain_root True 17979427 17450803 17346212 17819122 17674692
native 0 reference 639 chain_div True 15053837 15012503 14693585 15184862 15007757
native 0 reference 639 chain_rev True 14457628 14299426 14572549 14192255 14075877
native 0 reference 639 fast_root True 7488622 7976796 7681192 7607819 7924059
native 0 reference 639 fast_div True 7090363 7407217 6789155 7649791 6865405
native 0 reference 639 fast_rev True 7390664 6681285 6975916 7323040 6816405
native 0 reference 639 chain_root False 28155390 28278883 28716680 28844843 27958588
native 0 reference 639 chain_div False 40549766 41152947 40731261 41367166 40788182
native 0 reference 639 chain_rev False 40852849 40623216 40806547 40650339 40431737
native 0 reference 639 fast_root False 29343568 27125354 26795214 27369876 26618952
native 0 reference 639 fast_div False 37052065 37847571 41244772 41730676 39169156
native 0 reference 639 fast_rev False 39828607 39257264 38298452 38963040 38717794
native 0 after 639 chain_root True 17330850 17187978 16834745 16846616 17124551
native 0 after 639 chain_div True 14353616 14639291 14568615 14291526 14635128
native 0 after 639 chain_rev True 13965142 13826098 13977698 13693845 14466457
native 0 after 639 fast_root True 5871448 5679912 5165368 8152577 7837960
native 0 after 639 fast_div True 7307376 7224119 6851351 6886474 6772033
native 0 after 639 fast_rev True 6961296 6488434 6990499 6611682 6479005
native 0 after 639 chain_root False 28352333 27715158 28857497 28081052 27664838
native 0 after 639 chain_div False 40474641 39026052 40303108 39969385 40078341
native 0 after 639 chain_rev False 39460427 40193872 39397109 39067848 38228359
native 0 after 639 fast_root False 26575960 28220416 25789159 26381581 25513309
native 0 after 639 fast_div False 36220402 36235029 36227574 36246868 36662230
native 0 after 639 fast_rev False 36686864 36433696 36368096 36395605 36709202
native 1 after 639 chain_root True 16712936 16492327 16489893 16536097 16532373
native 1 after 639 chain_div True 14083080 13982233 13999403 14015915 14110102
native 1 after 639 chain_rev True 13587715 13582493 13578680 13590952 13571090
native 1 after 639 fast_root True 5137203 5124713 5114799 5173606 5125291
native 1 after 639 fast_div True 6659783 6679507 6659318 6719173 6669787
native 1 after 639 fast_rev True 6464444 6491089 7985994 7052653 6540554
native 1 after 639 chain_root False 26892751 26902886 26797828 26837229 26670751
native 1 after 639 chain_div False 38338181 38240733 38321507 38133649 38349849
native 1 after 639 chain_rev False 38060631 38099698 38063952 39018118 38198156
native 1 after 639 fast_root False 25804827 25678027 25773929 25694198 25803804
native 1 after 639 fast_div False 36272950 36228391 36305142 36285038 36270022
native 1 after 639 fast_rev False 36696049 36421321 36417146 37899371 36459934
native 1 reference 639 chain_root True 16804350 16702074 16633115 16628981 16619408
native 1 reference 639 chain_div True 14161434 14100705 14175739 15163675 14647085
native 1 reference 639 chain_rev True 14208918 14175895 13909239 14038940 14213990
native 1 reference 639 fast_root True 7330198 7728999 7415785 7898894 7444298
native 1 reference 639 fast_div True 7402373 6822704 6933483 7214227 6785626
native 1 reference 639 fast_rev True 6865019 6639074 7323381 6801580 7013407
native 1 reference 639 chain_root False 28046448 28561375 29248481 28028681 27754239
native 1 reference 639 chain_div False 39659886 40205521 40015388 40038256 40791721
native 1 reference 639 chain_rev False 40528851 40298316 39934815 39882113 39435658
native 1 reference 639 fast_root False 26670475 26932159 26648331 28606590 26461400
native 1 reference 639 fast_div False 37963910 37775411 44919308 40265404 40596340
native 1 reference 639 fast_rev False 39728728 39583791 40262704 38213223 39277398
native 2 reference 639 chain_root True 17941809 17407695 17584285 17368086 17222815
native 2 reference 639 chain_div True 14657715 14826953 14791989 14366391 14298267
native 2 reference 639 chain_rev True 13673837 13686075 13731028 13706621 13712189
native 2 reference 639 fast_root True 7333767 7346477 7341692 7330272 7326412
native 2 reference 639 fast_div True 6772038 6767647 6772189 6763091 7101152
native 2 reference 639 fast_rev True 6627979 6589778 6557311 6554024 6556987
native 2 reference 639 chain_root False 27305986 27071432 27118075 27644132 27328865
native 2 reference 639 chain_div False 39004514 38925425 39279349 39578350 39016975
native 2 reference 639 chain_rev False 38678694 38959171 38889062 39345409 38872503
native 2 reference 639 fast_root False 26061953 25915338 27700784 27223718 26133663
native 2 reference 639 fast_div False 36797143 36810346 37004895 36893586 36658626
native 2 reference 639 fast_rev False 36906291 36929341 36949361 36954076 36947302
native 2 after 639 chain_root True 17465387 16548724 17141026 16930911 16490945
native 2 after 639 chain_div True 13988704 14024769 13972453 13978079 13974836
native 2 after 639 chain_rev True 13563429 13572245 13575016 13561524 13563514
native 2 after 639 fast_root True 5126301 5133942 5185787 6010863 5332529
native 2 after 639 fast_div True 7006793 6667328 6666584 7235088 7343003
native 2 after 639 fast_rev True 6723589 6951816 6524616 6816697 7467907
native 2 after 639 chain_root False 27592127 27979702 27177472 27188600 27990768
native 2 after 639 chain_div False 39234720 39829844 39844177 39733498 39697995
native 2 after 639 chain_rev False 40527128 39082311 38864628 39415984 39254247
native 2 after 639 fast_root False 26425776 26013322 26697869 26519169 26062778
native 2 after 639 fast_div False 39023002 37027690 37903022 36659023 36315197
native 2 after 639 fast_rev False 37384301 37132318 36473841 36427101 36407153
native 3 after 639 chain_root True 16709723 16776408 17082168 16529089 16505309
native 3 after 639 chain_div True 14188588 14061825 14175934 14297001 14028737
native 3 after 639 chain_rev True 13578158 13571478 13577782 13584444 13581499
native 3 after 639 fast_root True 5121928 5134313 5134547 5125262 5126060
native 3 after 639 fast_div True 6658163 6665384 6682062 6672708 6659886
native 3 after 639 fast_rev True 6465765 6548804 6549536 6493086 6466816
native 3 after 639 chain_root False 27070692 26653815 26985922 26679173 26752578
native 3 after 639 chain_div False 38608435 38504272 38213056 38048342 39718590
native 3 after 639 chain_rev False 38090875 38018707 39117037 37996418 38542962
native 3 after 639 fast_root False 25788420 25610036 25722687 25593498 25687922
native 3 after 639 fast_div False 36192128 36704353 36497683 36888732 36460211
native 3 after 639 fast_rev False 36383163 36437763 36423140 36614992 36786843
native 3 reference 639 chain_root True 16888851 17071818 16640453 16639453 16647437
native 3 reference 639 chain_div True 14092421 14124073 14150617 14173158 14102450
native 3 reference 639 chain_rev True 13683172 13698303 13700049 13672954 13672531
native 3 reference 639 fast_root True 7327975 7347677 7939722 7836561 7437219
native 3 reference 639 fast_div True 6772715 6774993 6995200 7410594 6765853
native 3 reference 639 fast_rev True 6592085 6560978 6575017 6562843 6555041
native 3 reference 639 chain_root False 30694393 31260574 30703330 31412424 31845756
native 3 reference 639 chain_div False 39865204 40511409 40849063 39890025 40546221
native 3 reference 639 chain_rev False 40350607 40874315 40484662 40317850 41041852
native 3 reference 639 fast_root False 31968598 32215403 32412285 32047193 31704834
native 3 reference 639 fast_div False 39912587 39399487 39892600 39988176 40061348
native 3 reference 639 fast_rev False 39903247 39119612 39013572 39009034 39619705
wasm 0 reference 639 chain_root True 16202006 12925590 12251400 12256117 12260226
wasm 0 reference 639 chain_div True 13676445 13941897 13633763 13634737 13640285
wasm 0 reference 639 chain_rev True 13887630 13437749 13441546 13689108 13744119
wasm 0 reference 639 fast_root True 8733381 7773960 7506006 7576364 7415652
wasm 0 reference 639 fast_div True 8092170 8104976 8082129 8089690 8093807
wasm 0 reference 639 fast_rev True 8185044 7853497 7865010 8552263 8223658
wasm 0 reference 639 chain_root False 21642697 21390019 21723951 21374903 21354224
wasm 0 reference 639 chain_div False 55972848 55422614 55115507 54905835 55816808
wasm 0 reference 639 chain_rev False 54838732 55045911 54811775 54888843 54848659
wasm 0 reference 639 fast_root False 20565723 20621751 20595505 20651270 20857099
wasm 0 reference 639 fast_div False 53061892 54143539 53092944 53012063 53054760
wasm 0 reference 639 fast_rev False 53715996 54340005 53445784 53421327 53369392
wasm 0 after 639 chain_root True 15546614 9263787 9619055 9035622 8989936
wasm 0 after 639 chain_div True 14436460 13564868 13556110 13547426 14454036
wasm 0 after 639 chain_rev True 13614531 13448247 13462469 13442150 13456936
wasm 0 after 639 fast_root True 7320110 7859824 7592403 7641257 7424779
wasm 0 after 639 fast_div True 8109530 8149072 8336181 8275201 8299501
wasm 0 after 639 fast_rev True 8003441 8084445 7731075 8338839 7896656
wasm 0 after 639 chain_root False 20246501 19766633 20137852 19412472 19716449
wasm 0 after 639 chain_div False 28967948 28820632 29081168 28928488 28281478
wasm 0 after 639 chain_rev False 27998220 27794725 27870208 27923285 27822396
wasm 0 after 639 fast_root False 18812087 18772945 19124334 18731518 18520094
wasm 0 after 639 fast_div False 26730598 26620716 26743390 26914201 27025580
wasm 0 after 639 fast_rev False 27504068 28476336 29391132 28635637 27692814
wasm 1 after 639 chain_root True 12234470 8993712 9000387 9048836 9113133
wasm 1 after 639 chain_div True 13572251 14280618 14417197 13572734 13456438
wasm 1 after 639 chain_rev True 13913694 13401733 13395018 13360028 13374428
wasm 1 after 639 fast_root True 7288356 7615444 7289893 7288512 7290864
wasm 1 after 639 fast_div True 8001606 7992819 8021138 7980461 7980295
wasm 1 after 639 fast_rev True 7721129 7713537 7810595 7711816 8359135
wasm 1 after 639 chain_root False 21528679 20996028 23135200 28446187 32938012
wasm 1 after 639 chain_div False 46821947 34260216 28112200 27736100 28588238
wasm 1 after 639 chain_rev False 28356224 28027622 28679628 28386951 28190269
wasm 1 after 639 fast_root False 18143401 18144133 18254940 19218725 19691183
wasm 1 after 639 fast_div False 25401873 25883615 25812330 26456888 25210812
wasm 1 after 639 fast_rev False 25394154 25413933 25412399 25384977 26202133
wasm 1 reference 639 chain_root True 16444868 12240076 12283166 12249915 12430094
wasm 1 reference 639 chain_div True 13667602 13641988 13641526 13636078 13755763
wasm 1 reference 639 chain_rev True 13948724 13768958 13495693 14159020 13627767
wasm 1 reference 639 fast_root True 8763065 7480287 8415899 7477774 7536880
wasm 1 reference 639 fast_div True 8093624 8326614 8507590 8316692 8096407
wasm 1 reference 639 fast_rev True 7917092 7854418 7851008 7858449 7857408
wasm 1 reference 639 chain_root False 21644009 21948600 21632841 21647924 21620214
wasm 1 reference 639 chain_div False 56041796 55358841 55267455 55328810 56878377
wasm 1 reference 639 chain_rev False 55033020 55094722 56195668 56444695 57417995
wasm 1 reference 639 fast_root False 21194512 21499150 21788427 21355933 22103169
wasm 1 reference 639 fast_div False 56645108 55665420 56105509 55673748 55774890
wasm 1 reference 639 fast_rev False 55132227 55321338 54866802 54850234 55318080
wasm 2 reference 639 chain_root True 17236522 12851555 12381017 12543804 12313120
wasm 2 reference 639 chain_div True 14844098 13666898 13674685 13745449 13949350
wasm 2 reference 639 chain_rev True 15007846 13936822 13589280 13471540 13423012
wasm 2 reference 639 fast_root True 8384345 7415949 7423369 7416218 7419711
wasm 2 reference 639 fast_div True 8092568 8085532 8097097 9024034 8568148
wasm 2 reference 639 fast_rev True 8736829 7984070 7862037 7862103 7865020
wasm 2 reference 639 chain_root False 21357011 21407874 21361931 21602989 22179353
wasm 2 reference 639 chain_div False 54992963 54943719 56149613 55944645 55296143
wasm 2 reference 639 chain_rev False 55176448 54897391 55133089 55416913 54796556
wasm 2 reference 639 fast_root False 20588797 20607840 20654083 20566718 20708723
wasm 2 reference 639 fast_div False 53217400 53119940 53076859 53135741 53090387
wasm 2 reference 639 fast_rev False 54015105 53413338 53446169 53744996 53554231
wasm 2 after 639 chain_root True 11848904 8950463 8954666 9077663 8983133
wasm 2 after 639 chain_div True 13466878 13704031 13512801 13467246 13466236
wasm 2 after 639 chain_rev True 13778776 13390513 13685651 13383691 13432035
wasm 2 after 639 fast_root True 7290640 7738524 7608661 7391263 7376207
wasm 2 after 639 fast_div True 7988444 7993764 8107695 8226959 7988890
wasm 2 after 639 fast_rev True 7705066 7724318 7725667 7720107 7730295
wasm 2 after 639 chain_root False 19036428 19071469 19237309 19015464 19208908
wasm 2 after 639 chain_div False 27895641 28555873 28132328 27866887 27703916
wasm 2 after 639 chain_rev False 27873991 27724703 27138340 28322209 27854221
wasm 2 after 639 fast_root False 18826011 18937000 18697112 19755281 18425190
wasm 2 after 639 fast_div False 26229609 26095034 26308143 28526704 26469981
wasm 2 after 639 fast_rev False 26196064 26161247 26446060 26152755 26025296
wasm 3 after 639 chain_root True 11824561 9497122 8978679 9687975 9333599
wasm 3 after 639 chain_div True 13955496 14508373 13551121 13710571 13842553
wasm 3 after 639 chain_rev True 14565383 13672273 14076353 13684601 13622146
wasm 3 after 639 fast_root True 7300890 7326721 7295790 7290238 7289996
wasm 3 after 639 fast_div True 7976048 8058787 8050368 7997291 8117600
wasm 3 after 639 fast_rev True 7858794 7766747 7766288 8159228 7802727
wasm 3 after 639 chain_root False 19193462 19047114 19261794 18978162 19063906
wasm 3 after 639 chain_div False 27190147 27131231 27139674 27177446 27127915
wasm 3 after 639 chain_rev False 27448457 27025276 26753895 26798064 27248676
wasm 3 after 639 fast_root False 18127052 18303992 18127347 18486430 18163897
wasm 3 after 639 fast_div False 25160064 25161028 25226574 25133406 25361545
wasm 3 after 639 fast_rev False 25354959 25631568 25353455 25360376 25382641
wasm 3 reference 639 chain_root True 16494164 12221642 12259674 12236988 12233096
wasm 3 reference 639 chain_div True 13674428 14556524 13639585 13642088 13655304
wasm 3 reference 639 chain_rev True 13836892 13426409 13479246 13662995 13470132
wasm 3 reference 639 fast_root True 8306116 7421770 7421354 7422332 7415957
wasm 3 reference 639 fast_div True 8095809 8087507 8094868 8106366 8088398
wasm 3 reference 639 fast_rev True 7864231 7862232 7856830 7851899 7863958
wasm 3 reference 639 chain_root False 21409375 21312511 21333617 21311551 21334214
wasm 3 reference 639 chain_div False 56021738 55016142 55759042 54848914 55608493
wasm 3 reference 639 chain_rev False 54906811 55016898 54792041 54770326 56046443
wasm 3 reference 639 fast_root False 20614995 20630777 20623143 20569630 20627367
wasm 3 reference 639 fast_div False 53036508 55365344 54479059 55025230 54610915
wasm 3 reference 639 fast_rev False 54690311 55391533 55371298 55089806 56886503
target CW(hex) chain 5 elapsed ns samples
native 007f bench_add 5848795 5887051 5767142 5729799 5721547
native 007f bench_sub 5720205 5724529 5881713 5819078 5787012
native 007f bench_mul 5185353 5195185 5226407 5188247 5264845
native 007f chain_div 21115796 20771862 21637589 20671420 20647145
native 007f chain_rev 20639266 21067737 21213941 21430706 25384763
native 007f chain_root 50240065 47715099 50044229 49469758 49826794
native 007f bench_float 3206863 3356946 3317101 3208444 3263532
native 007f bench_int 1903074 1864784 1989870 2085203 1872440
native 047f bench_add 5701812 5957383 6179732 5776960 6169775
native 047f bench_sub 5723098 5786222 5843262 5881329 6020073
native 047f bench_mul 5194566 5165653 5346815 5289552 5151993
native 047f chain_div 21652566 21201729 21138417 21007348 21567101
native 047f chain_rev 21106238 21103696 21139949 20859403 20816597
native 047f chain_root 48490621 48605170 48921175 48724827 48294965
native 047f bench_float 3372575 3165542 3283599 3089772 3045750
native 047f bench_int 2113843 2007171 1988607 1967182 2069246
native 087f bench_add 5902778 6012130 6107549 5921331 5771596
native 087f bench_sub 5740329 5953318 5767266 5928482 6050085
native 087f bench_mul 5249731 5643245 5238997 5168995 5321406
native 087f chain_div 21472277 21002827 20754017 20541971 20792224
native 087f chain_rev 21220704 20551267 20737434 20610500 20388961
native 087f chain_root 48522479 48765154 48881476 48497760 47961806
native 087f bench_float 3032275 3068745 3067413 3064745 3062315
native 087f bench_int 1873738 2001269 1868289 1894649 1912815
native 0c7f bench_add 5713008 5769638 5685454 5682800 5717664
native 0c7f bench_sub 5686536 5672955 6080682 5816362 5929008
native 0c7f bench_mul 5277235 5370434 5425366 5508753 5295802
native 0c7f chain_div 20673573 20726928 20483621 20853175 20824044
native 0c7f chain_rev 20528232 20889608 20709284 20502441 20618056
native 0c7f chain_root 47326175 48093453 47890393 48106504 48517954
native 0c7f bench_float 3103042 3378329 3142995 3081163 3077398
native 0c7f bench_int 1922945 1808421 2140356 1867665 1970417
native 027f bench_add 5735210 6167400 5743849 5771128 6129875
native 027f bench_sub 5699144 6202421 5754922 5698847 6237708
native 027f bench_mul 5212012 5808070 5361600 5180836 5635126
native 027f chain_div 645802 588306 593859 589305 571440
native 027f chain_rev 571553 574372 568766 587625 571224
native 027f chain_root 676342 676009 676056 674517 692670
native 027f bench_float 3549850 3545410 3396637 3143461 3211663
native 027f bench_int 2080345 1955215 1813483 1744030 1763822
native 067f bench_add 5690107 5705682 5686114 5699218 5935816
native 067f bench_sub 5793659 6043687 5835668 5810220 6143185
native 067f bench_mul 5391240 5623248 5243512 5553258 5544394
native 067f chain_div 20932543 21549405 21183731 21108146 21363697
native 067f chain_rev 20510813 20521804 21106224 21088601 20911790
native 067f chain_root 50181016 51585713 49159058 48201844 47968406
native 067f bench_float 3045492 3045868 3086198 3146331 3075442
native 067f bench_int 2005388 1883146 1729621 1712669 2049982
native 0a7f bench_add 5788277 5838189 5697728 5690293 5699833
native 0a7f bench_sub 5718142 5911455 5742792 5701966 5722446
native 0a7f bench_mul 5161869 5119556 5128710 5178309 5106993
native 0a7f chain_div 20428549 20457931 20478641 20587092 20586020
native 0a7f chain_rev 20466585 21132122 21719262 21508112 20954810
native 0a7f chain_root 53693657 49751628 52450586 51740571 50966982
native 0a7f bench_float 3067792 3054160 3129402 3165351 3470295
native 0a7f bench_int 1884528 1751662 1746156 1742860 1730212
native 0e7f bench_add 6601847 5966950 6134390 6058093 6027603
native 0e7f bench_sub 5981617 6292717 5895190 6030527 5755540
native 0e7f bench_mul 5707273 5266025 5164442 5754207 5403591
native 0e7f chain_div 21908755 22289507 21528902 21305444 21190726
native 0e7f chain_rev 21244823 20961633 21906975 21200172 21527292
native 0e7f chain_root 50497711 51973005 49835106 50360152 49702740
native 0e7f bench_float 3044296 3285125 3449354 3231644 3081991
native 0e7f bench_int 1959390 1866419 2078394 2260974 1915024
native 037f bench_add 5697433 6134399 6091666 5843385 6333929
native 037f bench_sub 5722224 6172999 6035545 5779085 6279289
native 037f bench_mul 5436758 5567738 5830570 5622715 5485302
native 037f chain_div 21623211 21718747 21234516 21202418 23627576
native 037f chain_rev 24065122 23994956 24438618 22994493 21939947
native 037f chain_root 52077849 51372810 50681904 49992300 54332708
native 037f bench_float 3242948 3197377 3220143 3237231 3250116
native 037f bench_int 1839076 1736146 1890015 1978417 1875942
native 077f bench_add 5709029 5702239 5663812 5692849 5693436
native 077f bench_sub 5698599 5706626 5701817 5710173 6612354
native 077f bench_mul 5370005 5271665 5217891 5305013 5223487
native 077f chain_div 20804457 21307264 21248020 21134433 21025768
native 077f chain_rev 20433347 20911783 20763474 20500381 20974074
native 077f chain_root 48824813 48847192 47948645 48114655 48451195
native 077f bench_float 3139735 3286161 3068492 3059989 3068147
native 077f bench_int 1960753 1767579 1892146 1947032 1739037
native 0b7f bench_add 5966420 5786772 6048236 5829904 5721627
native 0b7f bench_sub 5922416 5855031 5748249 6210427 5903129
native 0b7f bench_mul 5305642 5538637 5468284 5405071 5543747
native 0b7f chain_div 20975365 21126918 21031499 21072324 20541781
native 0b7f chain_rev 21145477 21107741 21513467 20711631 21132517
native 0b7f chain_root 49064770 48338180 48454335 49095001 49118041
native 0b7f bench_float 3039631 3068697 3111990 3112558 3084368
native 0b7f bench_int 1905223 1887924 2064058 1723588 1860618
native 0f7f bench_add 5741798 5838351 6012492 6047754 5844087
native 0f7f bench_sub 5802699 5745025 5767988 5725102 5779394
native 0f7f bench_mul 5324734 5271705 5209397 5319695 5283589
native 0f7f chain_div 20884527 20505348 20599448 20598741 21045328
native 0f7f chain_rev 20436155 20550882 20356610 20394937 20465694
native 0f7f chain_root 48163855 48341292 52886278 48617023 53544945
native 0f7f bench_float 3451674 3245786 3322818 3408579 3293045
native 0f7f bench_int 1999132 2055125 1823804 2004165 1778904
wasm 007f bench_add 7892180 6831725 6707954 7359391 6849679
wasm 007f bench_sub 8662613 7552052 7481720 7177434 7344304
wasm 007f bench_mul 6287767 6499043 5981686 6010165 6124465
wasm 007f chain_div 23079369 23142092 22725026 23088366 23423001
wasm 007f chain_rev 22919081 24076322 23202834 22732917 22480760
wasm 007f chain_root 55541396 64714974 42098334 41589857 40609316
wasm 007f bench_float 7020776 3143970 3145900 3018475 4350460
wasm 007f bench_int 2058896 1809789 1764958 1763743 1760120
wasm 047f bench_add 6948714 6717028 7177517 6773867 6987859
wasm 047f bench_sub 7532980 7543098 7115633 7523772 7180589
wasm 047f bench_mul 6243913 6093894 5952772 6798611 6094065
wasm 047f chain_div 22853302 23462494 23228114 23216041 23296824
wasm 047f chain_rev 22852823 22490096 22887762 22829649 23272412
wasm 047f chain_root 38630693 38939109 38731242 38606903 38878934
wasm 047f bench_float 3185346 2993386 2869356 2905608 2929161
wasm 047f bench_int 1580031 1738142 1737900 1663362 1655178
wasm 087f bench_add 6624832 7315599 6741959 6954424 6741553
wasm 087f bench_sub 7379836 7319266 7083505 7059202 7076251
wasm 087f bench_mul 5962289 5961838 5953660 5961636 5952490
wasm 087f chain_div 23176332 22679069 22233888 22309015 22239285
wasm 087f chain_rev 22467130 22057394 22230711 22941288 22343667
wasm 087f chain_root 37952838 38094498 37693516 38073743 37943387
wasm 087f bench_float 2888890 2892644 2989149 2864121 2907233
wasm 087f bench_int 1608774 1623257 1578958 1603294 1614808
wasm 0c7f bench_add 6607973 6560755 6563606 6621858 6579907
wasm 0c7f bench_sub 7066191 7079969 7076715 7082317 7064802
wasm 0c7f bench_mul 5945343 5895020 5937424 5980639 5902102
wasm 0c7f chain_div 22302813 22456004 23227659 23126717 22689275
wasm 0c7f chain_rev 22502320 23070882 22578261 22617470 23051465
wasm 0c7f chain_root 37752166 38763663 39659815 38901767 38575606
wasm 0c7f bench_float 2978338 2965804 2878316 2966391 2969515
wasm 0c7f bench_int 2100402 1653415 1646139 1627125 1592156
wasm 027f bench_add 6794203 6683136 6543540 6645954 6602860
wasm 027f bench_sub 7063592 7068963 7153668 7401327 7242712
wasm 027f bench_mul 6159971 6036398 6428060 6073412 6128669
wasm 027f chain_div 548622 564379 547545 581474 604130
wasm 027f chain_rev 561699 574571 566691 564327 564621
wasm 027f chain_root 625231 625303 626307 601680 614229
wasm 027f bench_float 3211551 3019733 3012018 2952228 2980843
wasm 027f bench_int 1801291 1898916 2030516 1790016 1865961
wasm 067f bench_add 6625236 6958589 6675394 7034343 6640026
wasm 067f bench_sub 7438070 7429308 7642177 7127622 7376048
wasm 067f bench_mul 5958773 5888169 6343176 5952146 6162720
wasm 067f chain_div 22243553 22498856 22197235 22244186 22189351
wasm 067f chain_rev 22128197 21910289 22206132 21918559 22181961
wasm 067f chain_root 37791307 37996506 38326677 37493560 38108862
wasm 067f bench_float 3325094 2926087 2800410 2870025 2874345
wasm 067f bench_int 1593704 1637773 1574419 1578256 1593038
wasm 0a7f bench_add 6683629 6925937 6575957 6660797 6595427
wasm 0a7f bench_sub 7415208 7269768 7404969 7352929 7753362
wasm 0a7f bench_mul 6301843 6152642 6015946 6195885 5974335
wasm 0a7f chain_div 22425326 22339963 23227896 22496940 23388643
wasm 0a7f chain_rev 22985254 23837851 23205747 22975236 22227575
wasm 0a7f chain_root 39152961 38647996 38750423 39912092 40243875
wasm 0a7f bench_float 3173812 3347820 3351154 3036325 2840847
wasm 0a7f bench_int 1591759 1597124 1629280 1944748 1676636
wasm 0e7f bench_add 6621750 7106306 6704658 7040550 6727132
wasm 0e7f bench_sub 7881190 7181520 7532411 7370400 7090572
wasm 0e7f bench_mul 8684659 8116806 5977319 6411105 6076457
wasm 0e7f chain_div 22851334 22891854 23246072 22692716 22896648
wasm 0e7f chain_rev 22685316 23992426 22416702 22608043 23012519
wasm 0e7f chain_root 39205088 38777218 38953574 39789581 39274468
wasm 0e7f bench_float 2878766 3158316 3541983 3124587 2922186
wasm 0e7f bench_int 1675995 1686168 1743997 1739566 1728936
wasm 037f bench_add 6431627 6515049 6460442 6441276 6453057
wasm 037f bench_sub 6967381 6974635 6900762 7035373 6991320
wasm 037f bench_mul 5872093 5784647 5848394 6115414 5830051
wasm 037f chain_div 22036604 22006817 22315594 23712053 24439571
wasm 037f chain_rev 21747836 21971188 21776672 21761243 21757388
wasm 037f chain_root 37990078 38127883 39292436 41644278 39343111
wasm 037f bench_float 2974379 2937180 3067672 3013549 2935897
wasm 037f bench_int 1810896 1783730 1812779 1796108 1768076
wasm 077f bench_add 6712469 6436144 6259942 6688251 6355429
wasm 077f bench_sub 6737621 6669182 6637473 6684060 6650657
wasm 077f bench_mul 5870252 6232910 5994364 5974884 5977147
wasm 077f chain_div 22424038 22632944 22340306 22099767 22121315
wasm 077f chain_rev 21686105 21672545 21658979 21705861 21877320
wasm 077f chain_root 39999202 39179514 38628884 39755946 39473290
wasm 077f bench_float 3078881 3079603 3015985 3099570 3063367
wasm 077f bench_int 1566189 1631003 1616889 1595330 1600855
wasm 0b7f bench_add 6214199 6371628 6537593 6247270 6632395
wasm 0b7f bench_sub 6666853 6944891 6713657 6808125 6900137
wasm 0b7f bench_mul 6257898 5968835 5903598 6263229 6068216
wasm 0b7f chain_div 22594650 22807159 22623105 22377708 22061885
wasm 0b7f chain_rev 21617265 22390936 22214950 22527902 22431337
wasm 0b7f chain_root 40534669 39600654 37781690 37507109 39731950
wasm 0b7f bench_float 3144966 3031792 3057872 3154629 3576040
wasm 0b7f bench_int 1643781 1607435 1680552 1581424 1580628
wasm 0f7f bench_add 6969792 7061206 6631181 6989200 6800760
wasm 0f7f bench_sub 6672123 7140786 6907147 6757984 7336611
wasm 0f7f bench_mul 5941699 6614147 5986822 6437434 6173006
wasm 0f7f chain_div 23701916 22990611 23410212 24049869 23855800
wasm 0f7f chain_rev 23716539 22750493 23361841 23211243 23187593
wasm 0f7f chain_root 38425438 39236860 38583182 38401400 38319017
wasm 0f7f bench_float 3216259 3190639 3127510 3076990 3040151
wasm 0f7f bench_int 1691294 1793335 1609649 1583439 1667294
```

</details>

## Standalone PE 1 — original

The freestanding i686 Windows PE exposes a cdecl worker entry. The small static Linux i386 harness supplies thread creation, start and finish barriers, the fixed image mapping and clock. Two pthreads enter the PE concurrently with separate x87 state, scenes, stacks and framebuffers. There are no OS calls in the PE. This is a harness ABI, not a Windows desktop program. Each worker advances a 24-body system by direct summation with softened gravity and rasterizes shaded triangles into 64 × 48 pixels. Each frame hashes every position, velocity and pixel. The switch, indirect shader call, casts and square root survive compilation.

Reproduce at the repository root with the standalone multilib sysroot, Clang, LLD and LLVM tools. The build rejects imports, undefined object symbols and vector registers, checks direct calls against exports and disassembles the linked PE. The second command prints CW, steps, seed and the two worker checksums after asserting three identical rounds and distinct inputs and modes. Only locally compiled test code was run.

```sh
bash measure/pe/makepe.sh
python3 measure/pe/trials.py
```

```text
c0586c9f019213d429cdbd9f8c67c9c4a25153747fbdb17aa477b8cf0bc7ba44  .bench/pe/scene.exe
PE32 imports 0 undefined 0 SIMD registers 0 functions 8 instructions 499
x87 [('fadd', 5), ('faddp', 3), ('fdivr', 1), ('fild', 3), ('fistp', 3), ('fld', 12), ('fldcw', 7), ('fldz', 1), ('fmul', 7), ('fmulp', 2), ('fninit', 1), ('fnstcw', 3), ('fsqrt', 1), ('fst', 4), ('fstp', 8), ('fsubr', 2), ('fxch', 6)]
call 010013b8 switch 0100116b 01001172 01001197 01001183 01001190 0100117a 010011a1 010011ac 01001194
007f 1 42 4310355b 54822aae
027f 1 42 d60c300d 0235e7bf
007f 32 42 904532c7 e90fe363
027f 32 42 97d407b6 ff0a5fee
007f 32 43 c79689d3 af20778e
027f 32 43 f701a9ed f03906c4
007f 96 1234 95673a9b a9dffd2e
027f 96 1234 e84971af 1dd39f1d
original identical across 3 rounds, 2 threads
```

## Standalone PE 2 — whole-image translation

The standalone PE frontend covers all 1,362 virtual bytes of executable code, including alignment NOPs, and loads the non-code image at its preferred addresses. Every instruction has a router entry. Seven exports also have fused bodies. The indirect jump in palette stays in the router. No generated C or Wasm was edited. The native harness protects the original code with PROT_NONE. Wasm receives no executable bytes. Both lifts use the same per-worker entry and target assertions and check ESP, x87 stack balance and restored control word on return. Each lane has a private guest stack. In Node, two worker instances share one memory with separate Wasm stacks and disjoint scene arrays.

All 48 worker checksums per lift matched the original. Every run entered all eight functions and all eight case destinations. The single indirect call dispatched to both shader exports and the single indirect jump dispatched to the eight table targets. Any other destination at those sites traps. No unresolved transfers in these runs.

### Executable assumptions in this generation pipeline

* In measure/full/emit.py the default branch fixes the executable name, checks a Stage 4a scan hash, selects the PE lifter's .text, disables the upstream relocation override, takes instruction boundaries from .bench/4a/map.bin and checks indirect site counts against its TSV files. The output name prefix sample also selects partial generation. The standalone output uses lift.
* In measure/full/fuse.py the default branch opens that same named image, assumes one executable section and uses the matching map.bin, functions.tsv and blocks.tsv for addresses, ownership, indirect jumps and sizes. The shared router uses aligned 256-byte pages, 100 pages per unit and 32-bit flat addresses. The 512-byte fusion limit is a size policy. Neither flag liveness nor the x87 emitter needs a program-specific PC.
* Upstream MIT tools/lift.py defaults raw input to 00401000, expects a named .text for its PE reader, consults retpast.txt, recognizes a specific float-to-integer helper at 0075bed4, and enables tools/split_reloc.py address and instruction-site rewrites at image base 00400000. Those rewrites target settings, rendering, player arrays and port tables. The new path passes the actual VA to RawLifter, which has no IB and an empty return exception set. Our emitter handles calls. No upstream PE discovery, split rewrites or helper inlining is used. The raw test frontend in measure/full/raw.py separately assumes base 10000 and straight-line RET-delimited functions.
* The default build and validation scripts are separate from the new PE path. measure/discovery/{scan.py,check.py,run.sh} supply the original named image's map. measure/full/{gen.sh,all.sh,build.sh,compile.py} select the fixed workspace layout, probe generator, CPU profile and/or probe runtime. probes.py selects actual entries, byte patterns, holes and traps from that image. runtime.c and run.py exercise its generated probe.h. account.py, audit.py, project.py and check_opt.py use the corresponding image, discovery data, previous trap list or polling pattern. boundary.py, benchmark.py and isolate.py read that image for call or benchmark fixtures. ceiling.py, repeat.py, compare.py and isolate_run.py use the related fixed benchmark artifacts. measure/sites/{match.py,check.py} depend on the original executable and site data. None of these default image workflows was run.
* measure/full/flatpe.py is intentionally limited to controlled fixed i386 PE fixtures with one aligned, fully decodable code section, exported function starts, separate data and no imports, delayed imports, relocations or TLS. Export spans only guide optional fusion. It is not a discovery algorithm for arbitrary stripped binaries. measure/pe/image.py, dispatch.c, host.c and workers.js contain the fixture-specific ABI, one jump table, two shader targets, counts, two lanes and address-space layout. Addresses come from the fixture, with linker and stack placement chosen by makepe.sh, build.py and workers.js.

```sh
bash measure/pe/makepe.sh
bash measure/pe/generate.sh
setsid --fork --wait prlimit --as=3221225472 python3 measure/pe/build.py
python3 measure/pe/check.py
```

```text
PE code 1362 bytes 499 instructions 8 exports
liveness rounds 3 opaque boundaries 22 direct branches 19 arithmetic writers 90 defined bits 501 dead defined bits 386
shard 0 Counter({'guest bytes': 1362, 'instructions': 499, 'indirect jumps': 1, 'indirect calls': 1})
TOTAL {'instructions': 499, 'guest bytes': 1362, 'indirect jumps': 1, 'indirect calls': 1} regions 6 helpers 239 sources 3
PE code 1362 bytes 499 instructions 8 exports
fused {'instructions': 417, 'calls': 6, 'returns': 7, 'xmm locals': 0, 'opaque': 1, 'direct leaf calls': 3, 'entries': 7}
pc	bytes	assembly	reason
entry	bytes	unit
01001000	163	code0000.c
010010b0	173	code0000.c
010011c0	5	code0000.c
010011d0	15	code0000.c
010011e0	492	code0000.c
010013d0	180	code0000.c
01001490	194	code0000.c
native 48 worker checksums matched, 8/8 entries and 8/8 switch targets per worker
wasm 48 worker checksums matched, 8/8 entries and 8/8 switch targets per worker
```

## Standalone PE 3 — source-built Wasm ceiling

The same scene.c compiles directly with Real=float or double. The PE uses double storage and FLDCW to select the precision of each operation. Inputs stay in binary32 range and all constants are exact at both precisions. Both source modules use Wasm arithmetic and sqrt instructions including compiler vectorization, with FP contraction disabled. Their sole import is memory. No library math routines. The direct and lifted modules use the same two persistent Node workers and shared memory layout. The lifted path includes its normal coverage and return checks. Every measured pair of checksums agreed with hardware, including the 128-step benchmark.

Elapsed wall time includes dispatch and join, excludes compilation and worker startup, and covers two 128-step scenes. Each target first runs the four verification inputs three times and then three full-length warm-ups. The next nine samples are retained. The workers and controller share affinity to CPUs 1–3. Host scheduling affects these ratios, especially for the short direct runs.

| CW | Original ms | Lifted i386 ms | Lifted Wasm ms | Direct Wasm ms | Wasm ratio |
|---|---:|---:|---:|---:|---:|
| 007F | 2.934 | 120.120 | 86.421 | 0.859 | 100.553× |
| 027F | 1.120 | 51.613 | 46.376 | 0.967 | 47.975× |

A separate Wasm build timestamps the entry of integrate and the next raster for every step. For each of seven post-warm-up samples the larger worker sum divided by the observed wall interval gives the inclusive share of integration. The single-precision median is 95.72%. This includes address calculation and loop overhead. The single-precision FDIVR and FSQRT probes alone take 166.65 and 287.82 ns/op in Wasm. Each worker executes both 73,728 times per trial. The full workload and isolated costs justify testing the restricted fast path. The profiling run uses an extra clock import and is excluded from the main timing table.

Reproduce with the following command. Each workload row gives two checksums then nine raw elapsed ns and the median. The separate 007F rows use the same standalone modes.S arithmetic chains, PE seeded, on CPU 3. Each contains five elapsed ns for 131,072 operations and median ns/op. Profile lines contain lane, decimal CW, steps, seed and summed elapsed ns. The original profiling harness compared the step count to the seed. The recorded run checks it against the step argument.

```sh
bash measure/pe/speed.sh
```

```text
single original 498fe9bc c2df8cd3 3024660 3008016 2912339 2934087 2905213 2902654 2951572 2949777 2750077 median 2934087
single native 498fe9bc c2df8cd3 120120255 122042747 122086250 119313174 117648380 120085703 121620156 119748066 121171782 median 120120255
single lift 498fe9bc c2df8cd3 81978365 83140253 86421090 83402840 95826269 97385867 92209782 90342657 85784902 median 86421090
single direct 498fe9bc c2df8cd3 969669 847323 878641 855756 859461 859301 870388 883906 841101 median 859461
single translated/source 100.553x
single profile wall ns 101180944 88734902 89141921 88377332 87861884 83601629 81607304 81186916
double original df74258c a7d8e99d 1329271 1103930 1103627 1113787 1114988 1121598 1150101 1119771 1137228 median 1119771
double native df74258c a7d8e99d 46647161 47924569 53304489 54596159 52764622 50525067 53285011 50292791 51613226 median 51613226
double lift df74258c a7d8e99d 49885308 53006241 46375709 46379537 45220984 45205808 45264096 46471868 44832372 median 46375709
double direct df74258c a7d8e99d 895007 970353 1015442 986285 993014 962527 958301 946578 966660 median 966660
double translated/source 47.975x
double profile wall ns 54254468 48695798 49357517 47678871 48716789 49061041 49527750 48295988
007f native bench_add 6375703 6408203 5953391 5773906 6516288 ns/op 48.6428
007f native bench_sub 7336422 6999117 6377996 7014635 6326710 ns/op 53.3990
007f native bench_mul 5817764 5557442 5839349 5709625 5491255 ns/op 43.5610
007f native chain_div 22299168 22092826 22214533 21207437 21328183 ns/op 168.5549
007f native chain_rev 22358229 21200674 21167600 21577905 21143464 ns/op 161.7483
007f native chain_root 50590133 48262718 48710491 48241137 48230988 ns/op 368.2153
007f wasm bench_add 8252653 6284017 6281347 6582481 6212900 ns/op 47.9432
007f wasm bench_sub 7280205 6826446 6663403 6672077 6714853 ns/op 51.2303
007f wasm bench_mul 5954792 6070927 6237159 5915475 6163271 ns/op 46.3175
007f wasm chain_div 22061332 22008149 22034176 22283600 22101387 ns/op 168.3146
007f wasm chain_rev 21842752 21843146 21956674 21838352 21844332 ns/op 166.6500
007f wasm chain_root 37725058 38629615 37661663 38098878 37650881 ns/op 287.8194
integrate 0 127 128 1234 94286809
integrate 1 127 128 1234 95920493
integrate 0 127 128 1234 84310237
integrate 1 127 128 1234 84715337
integrate 1 127 128 1234 84485310
integrate 0 127 128 1234 85327723
integrate 1 127 128 1234 84189487
integrate 0 127 128 1234 84535813
integrate 1 127 128 1234 83333957
integrate 0 127 128 1234 83249677
integrate 1 127 128 1234 80254030
integrate 0 127 128 1234 80081764
integrate 1 127 128 1234 78483434
integrate 0 127 128 1234 78294803
integrate 0 127 128 1234 77853888
integrate 1 127 128 1234 78030528
integrate 0 639 128 1234 47493818
integrate 1 639 128 1234 49199395
integrate 0 639 128 1234 44393045
integrate 1 639 128 1234 45066987
integrate 0 639 128 1234 45378822
integrate 1 639 128 1234 45607500
integrate 1 639 128 1234 44245222
integrate 0 639 128 1234 44145218
integrate 0 639 128 1234 44624157
integrate 1 639 128 1234 45063523
integrate 0 639 128 1234 44624376
integrate 1 639 128 1234 45710825
integrate 0 639 128 1234 45383551
integrate 1 639 128 1234 46212070
integrate 0 639 128 1234 44496260
integrate 1 639 128 1234 44905640
single integration median share 95.72%
double integration median share 92.80%
```

## Standalone PE 4 — guarded binary32 arithmetic

The integer implementation remains the fallback for every rejected PC24 case. The new branch runs only with nearest-even and all exceptions masked. It inspects original binary64 bits before any conversion. A normal binary32 operand must have exponent −126 through 127, no extra x87 exponent or significand bits, no exceptional input flags and 29 zero low fraction bits. Zeros, subnormals, infinities, NaNs and wider values go to software.

* Multiplication needs at most 48 significand bits. Addition and subtraction are admitted only for exponent gaps at most 28, requiring at most 24 + 28 + 1 = 53 bits. The intermediate is exact in binary64. Only exponents −125 through 125 proceed to a single binary32 rounding. The exact and rounded magnitudes determine PE and deferred C1.
* FDIV and FDIVR use a single binary32 division on exactly representable inputs. Exponent differences −124 through 125 leave room for both normalization and a rounding carry. Positive normal binary32 square roots are well inside range. Both operations use the existing exact product checks with the widened binary32 result for precision and rounding direction. The build uses native SSE scalar instructions or Wasm arithmetic with contraction disabled. The standalone host uses nearest-even. The guest control word remains per thread.

The 128-step single-precision median fell from 86.421 to 20.286 ms in translated Wasm (4.26×) and from 120.120 to 15.469 ms in the native lift (7.77×). The direct Wasm ceiling is still much faster. These are separate runs, with scheduler variation visible in the raw data. The direct compiler also has freedom to use SIMD. No claim about a different executable or a browser frame budget follows from this test.

| CW | Original ms | Lifted i386 ms | Lifted Wasm ms | Direct Wasm ms | Wasm ratio |
|---|---:|---:|---:|---:|---:|
| 007F | 1.094 | 15.469 | 20.286 | 0.896 | 22.649× |
| 027F | 2.148 | 46.905 | 45.046 | 0.958 | 47.037× |

| 007F operation | Native before ns | Native after ns | Wasm before ns | Wasm after ns |
|---|---:|---:|---:|---:|
| FADD | 48.6428 | 11.1389 | 47.9432 | 17.3436 |
| FSUB | 53.3990 | 10.4040 | 51.2303 | 17.5915 |
| FMUL | 43.5610 | 9.9106 | 46.3175 | 17.6886 |
| FDIV | 168.5549 | 10.3920 | 168.3146 | 18.6592 |
| FDIVR | 161.7483 | 9.9770 | 166.6500 | 17.9401 |
| FSQRT | 368.2153 | 8.8095 | 287.8194 | 9.7047 |

Both lifts matched all 303,780 records per target across the 12-mode matrix, the original 12,322 records, 786 status checkpoints and another 54,360 guard and boundary records. The new cases include widened binary32 inputs, adjacent binary64 values, ties, cancellation, result exponent bounds, sticky PE and all rounding directions. All 81 expected traps per target still fired. All 24 original 027F timing checks against rebuilt 5ac70aa remained below the 10% slowdown limit. The PE checksums matched in both modes across hardware, both lifts and the two respective source builds.

Reproduce in one command. The following log extracts use the same field order as steps 2 and 3 and the standalone precision matrix above.

```sh
bash measure/pe/verify.sh
```

<details>
<summary>Workload times, raw arithmetic nanoseconds and regression results</summary>

```text
single original 498fe9bc c2df8cd3 1071658 1076065 1096952 1105892 1094158 1077243 1107838 1081286 1176552 median 1094158
single native 498fe9bc c2df8cd3 14923898 15091239 15711523 15439581 15632114 15127404 15468680 15935718 15881595 median 15468680
single lift 498fe9bc c2df8cd3 20737773 20150337 19846704 20239157 22238238 21333638 20563124 19844997 20286233 median 20286233
single direct 498fe9bc c2df8cd3 895683 833888 905117 990512 921752 878204 844869 828358 896603 median 895683
single translated/source 22.649x
single profile wall ns 29580370 20684418 21339230 20745558 21108669 20466125 20233160 20541214
double original df74258c a7d8e99d 2189891 2273238 2202785 2070227 1125047 2148233 2300363 1200126 1294988 median 2148233
double native df74258c a7d8e99d 45639997 45877867 47068475 51292789 46905231 47640566 47757856 45780843 46317164 median 46905231
double lift df74258c a7d8e99d 44226150 45322044 45685859 44939338 45681493 43525810 44985486 45256158 45045744 median 45045744
double direct df74258c a7d8e99d 1003903 995980 957674 1003562 1020959 952303 920043 893649 874507 median 957674
double translated/source 47.037x
double profile wall ns 51623843 47777675 45376964 44588939 43421425 44423525 43702940 43688634
007f native bench_add 1459995 1586981 1465225 1386251 1416643 ns/op 11.1389
007f native bench_sub 1379840 1363677 1358451 1342801 1417047 ns/op 10.4040
007f native bench_mul 1279950 1299005 1342500 1277459 1308127 ns/op 9.9106
007f native chain_div 1335049 1362097 1328674 1380547 1397317 ns/op 10.3920
007f native chain_rev 1307699 1306459 1299574 1311963 1309589 ns/op 9.9770
007f native chain_root 1145655 1209019 1154685 1158886 1110492 ns/op 8.8095
007f wasm bench_add 4659921 2574454 2221325 2120280 2273254 ns/op 17.3436
007f wasm bench_sub 2813491 2453820 2213134 2074426 2305752 ns/op 17.5915
007f wasm bench_mul 2586945 2191952 2822079 2318484 2165782 ns/op 17.6886
007f wasm chain_div 4354667 2445700 3681065 2355807 2358697 ns/op 18.6592
007f wasm chain_rev 2290602 2337771 2351450 2366746 2460031 ns/op 17.9401
007f wasm chain_root 1237681 1307962 1272019 1788205 1266319 ns/op 9.7047
integrate 1 127 128 1234 20386390
integrate 0 127 128 1234 24014201
integrate 0 127 128 1234 16725684
integrate 1 127 128 1234 16884055
integrate 0 127 128 1234 16564268
integrate 1 127 128 1234 16836311
integrate 0 127 128 1234 17206704
integrate 1 127 128 1234 16955685
integrate 0 127 128 1234 17015104
integrate 1 127 128 1234 17419254
integrate 0 127 128 1234 16943822
integrate 1 127 128 1234 16825067
integrate 0 127 128 1234 16478769
integrate 1 127 128 1234 16805435
integrate 0 127 128 1234 16742968
integrate 1 127 128 1234 16740109
integrate 1 639 128 1234 45478965
integrate 0 639 128 1234 46278551
integrate 1 639 128 1234 42583497
integrate 0 639 128 1234 43304726
integrate 1 639 128 1234 41105505
integrate 0 639 128 1234 41121379
integrate 1 639 128 1234 40827903
integrate 0 639 128 1234 40461161
integrate 1 639 128 1234 39384951
integrate 0 639 128 1234 39431174
integrate 1 639 128 1234 39567353
integrate 0 639 128 1234 40092688
integrate 1 639 128 1234 39787154
integrate 0 639 128 1234 39724744
integrate 1 639 128 1234 39917736
integrate 0 639 128 1234 39728834
single integration median share 82.52%
double integration median share 90.81%
native 48 worker checksums matched, 8/8 entries and 8/8 switch targets per worker
wasm 48 worker checksums matched, 8/8 entries and 8/8 switch targets per worker
native records 12322
native mismatches 0 result 0 status 0
wasm records 12322
wasm mismatches 0 result 0 status 0
native checkpoints 786 mismatches 0
wasm checkpoints 786 mismatches 0
native 007f 25315 records 0 mismatches {}
native 047f 25315 records 0 mismatches {}
native 087f 25315 records 0 mismatches {}
native 0c7f 25315 records 0 mismatches {}
native 027f 25315 records 0 mismatches {}
native 067f 25315 records 0 mismatches {}
native 0a7f 25315 records 0 mismatches {}
native 0e7f 25315 records 0 mismatches {}
native 037f 25315 records 0 mismatches {}
native 077f 25315 records 0 mismatches {}
native 0b7f 25315 records 0 mismatches {}
native 0f7f 25315 records 0 mismatches {}
wasm 007f 25315 records 0 mismatches {}
wasm 047f 25315 records 0 mismatches {}
wasm 087f 25315 records 0 mismatches {}
wasm 0c7f 25315 records 0 mismatches {}
wasm 027f 25315 records 0 mismatches {}
wasm 067f 25315 records 0 mismatches {}
wasm 0a7f 25315 records 0 mismatches {}
wasm 0e7f 25315 records 0 mismatches {}
wasm 037f 25315 records 0 mismatches {}
wasm 077f 25315 records 0 mismatches {}
wasm 0b7f 25315 records 0 mismatches {}
wasm 0f7f 25315 records 0 mismatches {}
native 81 expected traps verified, reserved PC 4 unmasked 72 tbyte 5
wasm 81 expected traps verified, reserved PC 4 unmasked 72 tbyte 5
027f native chain_root set 5.3991 5.3860 0.9976x ok
027f native chain_div set 4.5098 4.5184 1.0019x ok
027f native chain_rev set 4.4102 4.3799 0.9931x ok
027f native fast_root set 2.3316 1.6462 0.7061x ok
027f native fast_div set 2.1647 2.1497 0.9931x ok
027f native fast_rev set 2.0868 2.1661 1.0380x ok
027f native chain_root clear 8.6258 8.8385 1.0247x ok
027f native chain_div clear 12.6977 12.4962 0.9841x ok
027f native chain_rev clear 12.5928 12.4814 0.9912x ok
027f native fast_root clear 8.3685 8.4948 1.0151x ok
027f native fast_div clear 11.8049 11.7926 0.9990x ok
027f native fast_rev clear 12.1958 11.7682 0.9649x ok
027f wasm chain_root set 3.9561 3.2598 0.8240x ok
027f wasm chain_div set 4.3436 4.2393 0.9760x ok
027f wasm chain_rev set 4.3512 4.3424 0.9980x ok
027f wasm fast_root set 2.3384 2.4043 1.0282x ok
027f wasm fast_div set 2.5804 2.5914 1.0043x ok
027f wasm fast_rev set 2.5037 2.5087 1.0020x ok
027f wasm chain_root clear 6.8088 6.2018 0.9109x ok
027f wasm chain_div clear 17.3681 8.8557 0.5099x ok
027f wasm chain_rev clear 17.2668 8.7683 0.5078x ok
027f wasm fast_root clear 6.4524 5.8932 0.9133x ok
027f wasm fast_div clear 16.6082 8.1277 0.4894x ok
027f wasm fast_rev clear 16.7627 8.1485 0.4861x ok
native single path and guard records 54360 mismatches 0
wasm single path and guard records 54360 mismatches 0
```

</details>

## Standalone PE comparison and fast-mode experiment

### 1. Generator identity before this experiment

Yes, the current strict frontend shares the full generator. This comparison is of the source paths, with only the standalone fixture built. The historical full image predates the later standalone x87 work.

| Files | Shared behavior and differences |
|---|---|
| measure/full/emit.py, flatpe.py, upstream MIT tools/lift.py | Same instruction templates, page router, operation factoring, traps and tables. The default path checks a fixed scan and consumes the discovery map with Lifter. The PE option takes RawLifter at the section VA, a complete linear decode and exported starts. It bypasses upstream PE-specific rewrites. See the executable assumptions above. |
| measure/full/liveness.py, x87.py, runtime.h, x87.h, soft87.h | Shared integer flag analysis, x87 emission, CPU state and math. generate.sh sets X87PC=1 for the control-word matrix. |
| measure/full/fuse.py | Same 512-byte limit, register locals, direct leaf binding, call synchronization and alternate entries. Default candidates use reachable sizes and uniquely owned blocks from discovery and exclude indirect jumps. PE candidates use export spans trimmed of trailing NOPs, reject opaque jumps during fusion and add TRACE_ENTRY hooks. Seven fused entries here, with the palette switch on the router. |
| measure/pe/generate.sh, build.py, measure/x87/toolchain.py vs measure/full/gen.sh, compile.py, build.sh | Standalone skips discovery and probes, uses the same optimized translation options including -O2, disabled FP contraction, -m32 SSE2 host and threaded SIMD Wasm. Separate objects, linker layout, shared 32 MiB Wasm memory and exported run ABI. |
| measure/pe/image.py, dispatch.c, trace.h, host.c, workers.js vs measure/full/probes.py, runtime.c, scope.h, unwind.c, controls.inc, worker.js | Fixture mapping, two lanes, checked call/jump targets, trace coverage and balanced exits replace the probe harness and unwind infrastructure. No validation of that infrastructure follows from this experiment. |

### 2. Strict integration profile

One pinned worker, lane 0, seed 1234, 128 steps, 110 single or 60 double jobs. Sample period 73,391 ns, SIGEV_THREAD_ID, only from integrate entry to raster entry. The interval includes return and re-entry overhead. Profiling builds add -g and boundary markers. No per-instruction instrumentation or forced outlining. Wasm uses Node TurboFan with Liftoff disabled. The two-lane speed tests use ordinary builds.

| target | samples | x87 math | stack | guest memory | registers | calls | flags | unresolved |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| i386 007f | 20443 | 65.97% | 3.71% | 3.12% | 0.00% | 5.37% | 21.83% | 0.01% |
| Wasm 007f | 28969 | 21.42% | 12.83% | 2.96% | 0.56% | 29.32% | 31.24% | 1.67% |
| i386 027f | 43477 | 90.04% | 2.27% | 0.71% | 0.00% | 1.84% | 5.12% | 0.02% |
| Wasm 027f | 43052 | 50.22% | 15.81% | 3.48% | 2.61% | 11.13% | 13.92% | 2.84% |

Exclusive sampled-PC estimates. attribute.py disassembles native code and maps V8 JIT instructions back to CODE-relative Wasm offsets and DWARF lines. It keeps inline chains and raw PCs in the local TSVs. All native samples had exact PCs. V8 publishes sparse positions, with 12620/28969 and 12898/43052 exact position hits. Other mapped instructions use the nearest position within that compiled function. Attribution across adjacent categories is approximate, especially on Wasm. Unmapped PCs remain in the denominator. A zero register share means no isolated register-only samples. Address arithmetic, spills and combined instructions are charged to the owning source operation. These percentages are not independent speedups.

Math includes classification, scaling, rounding and wide integer helpers. Flags includes sticky precision checks, deferred C1 and integer predicates. Stack includes tags, exponent slots and swaps. Memory includes operand unpacking. Calls includes dispatch, argument preparation and returns. For example V8 spills 16-byte FX arguments with vmovdqu on the arithmetic call lines. Native single samples cluster at the inlined single87 precision test. Native double spends most time inside fx_soft and its arithmetic and rounding helpers. The integration leaf contains no guest calls inside its pair loop.

```sh
bash measure/pe/generate.sh
setsid --fork --wait prlimit --as=3221225472 python3 measure/pe/profile_build.py
bash measure/pe/sample.sh
python3 measure/pe/attribute.py
```

### 3. Opt-in fast PE fusion

Strict remains the default and reference. measure/full/fast.py is invoked from fuse.py only by explicit PE mode selection. The relaxed leaf uses float or double arithmetic and sqrt with contraction disabled, volatile guest accesses, local ST slots and the existing local register scheme. Five CMP/Jcc pairs lower directly to predicates only when liveness proves no downstream flag read on either edge, with no internal entry at Jcc. Other integer flags keep the existing conservative masks. The generated router remains available at interior PCs.

Only integrate qualifies here, with depth 0 at both boundaries and a maximum of seven. The pass follows back edges and branches and rejects mismatched depths, bad operands, calls, control changes and unsupported x87 operations. Each entry checks the current thread's empty tags, TOP and masked nearest CW 007f or 027f. Other cases execute strict. Status consumers such as FNSTSW, FNSTENV or FXSAVE disable relaxed FP for the whole closed image. Integer casts and changes to CW in raster remain strict. fast_test.py exercises rejection cases and generated guards.

This mode intentionally gives up x87 extended exponent range, exception bookkeeping and wide input precision within the relaxed region. Single narrows inputs to f32. It assumes the sole outputs of the closed fixture are the lane checksums. It is unsuitable for external observers of hidden x87 state. No blanket claim of x87 equivalence.

Whole two-worker wall time in ms, medians of nine, seed 1234, 128 steps. The plain variant uses plain arithmetic with the context ST ring. Slots changes that ring to scalar locals. Context is a side experiment with scalar ST slots and GPRs addressed through the CPU struct, so compare context with slots to isolate register localization already in strict. Fast adds direct comparison predicates to slots.

| target | strict | plain | slots | context | fast |
|---|---:|---:|---:|---:|---:|
| native 007f | 19.548 | 5.487 | 3.535 | 3.288 | 3.393 |
| Wasm 007f | 24.223 | 4.359 | 4.158 | 4.256 | 4.353 |
| native 027f | 57.877 | 5.361 | 3.847 | 3.676 | 3.748 |
| Wasm 027f | 55.704 | 4.437 | 4.576 | 4.198 | 3.965 |

The large improvement is plain arithmetic plus omission of unobserved status. Native scalar stack slots also helped consistently. Smaller changes vary in sign within the observed spread. Source-level locals can be optimized to the same machine operations as struct fields.

Zero differences among 176 lane checksums per target per variant. Strict also matched original. Inputs per CW were (steps,seed) = (1,42), (32,42), (32,43), (96,1234) repeated three times, the product of steps {2,17,65,192} and seeds {0,1,101,2147483648,4294967295}, then (128,1234) twelve times. The runner prints every mismatch with CW, steps, seed, lane and both outputs. Raw samples follow in ns.

```sh
for mode in strict plain context slots fast; do bash measure/pe/generate.sh "$mode"; done
setsid --fork --wait prlimit --as=3221225472 python3 measure/pe/build.py strict plain context slots fast
PYTHONPATH=.bench/deps driver-wasm-port/.venv/bin/python measure/pe/fast_test.py
python3 measure/pe/fast_time.py ablation
```

```text
007f native strict 498fe9bc c2df8cd3 18511387 19434102 20453928 19616624 18356546 21429430 21622335 18287743 19547558 median 19547558
007f wasm strict 498fe9bc c2df8cd3 25427716 24025733 23238549 26731647 22610967 24223460 25714893 22171475 25879729 median 24223460
007f native plain 498fe9bc c2df8cd3 5213177 6014111 5486704 5579744 6871360 5861983 5280665 5347184 5168704 median 5486704
007f wasm plain 498fe9bc c2df8cd3 5125549 3998107 4559386 4203353 4038522 3980916 4358502 5430062 5102187 median 4358502
007f native context 498fe9bc c2df8cd3 3054810 3127940 2948675 5058195 3555867 3287989 3367505 3219136 3359809 median 3287989
007f wasm context 498fe9bc c2df8cd3 4356909 4627992 4346138 6212150 4256411 3822730 4245292 4110946 4202550 median 4256411
007f native slots 498fe9bc c2df8cd3 3809277 3565340 3535141 3363575 3259924 3189595 3327723 3941499 3643876 median 3535141
007f wasm slots 498fe9bc c2df8cd3 5007437 3869717 4254622 4109215 3969985 4157634 4571900 5948304 4022656 median 4157634
007f native fast 498fe9bc c2df8cd3 3219732 3238425 3392530 3205578 4515579 3450298 3481922 3542733 3193671 median 3392530
007f wasm fast 498fe9bc c2df8cd3 5040657 4570882 4352813 3772275 3524976 4064526 4396528 4412039 3640199 median 4352813
checked 88 outputs per variant per target
027f native strict df74258c a7d8e99d 56211530 57876856 55817443 60148306 58812466 57197845 58955149 56433384 58821126 median 57876856
027f wasm strict df74258c a7d8e99d 62683649 55703511 54801964 54965322 56212030 55811845 56736728 55439115 53268132 median 55703511
027f native plain df74258c a7d8e99d 5148911 5361396 5428039 6317846 5187012 6795700 5269240 5698154 5217413 median 5361396
027f wasm plain df74258c a7d8e99d 4948952 5130413 5251028 5139514 4202563 4436934 4144400 3660043 4049790 median 4436934
027f native context df74258c a7d8e99d 3612708 3476874 3676068 3538148 4120774 4368989 4919079 4249380 3486426 median 3676068
027f wasm context df74258c a7d8e99d 4198389 4142068 3884453 5502246 4480052 5404197 3942210 3971409 4247900 median 4198389
027f native slots df74258c a7d8e99d 3958906 3520720 3846886 3958713 3401940 3771503 4116129 3757066 4750972 median 3846886
027f wasm slots df74258c a7d8e99d 5018231 3973919 4576014 3756519 3851013 5367023 5234798 4663195 3861303 median 4576014
027f native fast df74258c a7d8e99d 3446821 4567395 4139947 5177817 4080137 3504080 3630533 3748442 3477001 median 3748442
027f wasm fast df74258c a7d8e99d 3764158 4000893 5099206 3964927 3816259 3988666 3738471 3760138 5023837 median 3964927
checked 88 outputs per variant per target
differences 0
```

### 4. Standalone gate, initial candidate PASS

All three runs per precision were within 5x on native and Wasm. Zero repair rounds. No output differences on either lane including warmups (288 lane results per target). Each row used fresh original i386, translated i386 and Node processes, two worker lanes on CPUs 1-3, the four standard cases three times then 12 jobs of 128 steps with seed 1234. As in speed.py the ratio uses each process's median of the last nine jobs over the original machine-code median. The measured interval includes dispatch, integration, raster, checksums and worker synchronization.

| run | CW | original ms | native ms | native ratio | Wasm ms | Wasm ratio |
|---|---|---:|---:|---:|---:|---:|
| 1 | 007f | 1.261 | 3.574 | 2.834 | 4.247 | 3.368 |
| 2 | 007f | 1.328 | 3.580 | 2.696 | 3.818 | 2.875 |
| 3 | 007f | 2.344 | 3.784 | 1.614 | 4.696 | 2.004 |
| 1 | 027f | 1.490 | 3.853 | 2.586 | 3.914 | 2.627 |
| 2 | 027f | 1.297 | 3.566 | 2.749 | 4.356 | 3.358 |
| 3 | 027f | 1.280 | 3.642 | 2.845 | 4.006 | 3.130 |

The original single run 3 was unusually slow. Even dividing the slowest Wasm median by the fastest original median within each CW gives 3.72x single and 3.40x double. This gate applies to this standalone workload only. Raw ns from python3 measure/pe/fast_time.py gate follow.

```text
1 007f original 498fe9bc c2df8cd3 1760159 2083996 1241783 1228806 1650631 1278899 1238164 1257977 1261179 median 1261179 ratio 1.0000
1 007f native 498fe9bc c2df8cd3 3823710 3797452 3253874 3492663 5822080 3291077 3157210 3864870 3573607 median 3573607 ratio 2.8335
1 007f wasm 498fe9bc c2df8cd3 5807532 4496153 4016649 3944343 3894884 3935918 4247399 5849098 5039099 median 4247399 ratio 3.3678
1 027f original df74258c a7d8e99d 1291020 1280831 1295574 1829596 1404249 1927003 1577848 1787205 1489870 median 1489870 ratio 1.0000
1 027f native df74258c a7d8e99d 5058603 3852904 3490996 3868988 3398808 3648086 3820751 4207848 4834186 median 3852904 ratio 2.5861
1 027f wasm df74258c a7d8e99d 3857512 3631454 3914239 4059149 4802502 5043675 3697130 3970729 3622080 median 3914239 ratio 2.6272
2 007f original 498fe9bc c2df8cd3 1408155 1227568 1613329 1470292 1396457 1328027 1215671 1193861 1280693 median 1328027 ratio 1.0000
2 007f native 498fe9bc c2df8cd3 3702894 3135542 3789377 3579839 3060428 4302735 3323970 3231874 3702363 median 3579839 ratio 2.6956
2 007f wasm 498fe9bc c2df8cd3 3679566 4024399 4641006 3895424 3788859 4651784 3817643 3561663 3715885 median 3817643 ratio 2.8747
2 027f original df74258c a7d8e99d 1514375 1297114 1375972 1302030 1179117 1221738 1243540 1250277 1344709 median 1297114 ratio 1.0000
2 027f native df74258c a7d8e99d 3725646 3432375 4680834 4707470 3565879 3405952 3977734 3308303 3107658 median 3565879 ratio 2.7491
2 027f wasm df74258c a7d8e99d 5084295 4356119 4257361 4169842 3801656 3724838 4427245 4604284 4648272 median 4356119 ratio 3.3583
3 007f original 498fe9bc c2df8cd3 2343868 2397255 2431615 1900215 2877096 3002322 2211887 1344301 1258698 median 2343868 ratio 1.0000
3 007f native 498fe9bc c2df8cd3 3869445 3100569 3498025 3788776 3637236 3783940 3279503 4534765 5260515 median 3783940 ratio 1.6144
3 007f wasm 498fe9bc c2df8cd3 4394335 4871353 6211589 5384999 4324284 4696074 4599752 4223926 5334972 median 4696074 ratio 2.0036
3 027f original df74258c a7d8e99d 1344895 1271858 1254479 1279928 1271387 1302992 1294572 1235732 1432736 median 1279928 ratio 1.0000
3 027f native df74258c a7d8e99d 4056596 3728507 4575231 3984792 3449241 3641957 3589886 3477398 3496487 median 3641957 ratio 2.8454
3 027f wasm df74258c a7d8e99d 4058902 3912031 3812246 3929612 4006276 3594448 4663971 5123018 4296226 median 4006276 ratio 3.1301
PASS errors 0
```

## Open-source standalone PE trial, step 1 only

Three independently runnable C programs from [raylib 5.5](https://github.com/raysan5/raylib/releases/tag/5.5), each with its own main and an 800×450 window. Using the same graphics library isolates differences in the guest program. Only upstream sources and release metadata/binaries were inspected. No candidate was built or run. Selection is pending.

| Program and upstream source | Code licence | Guest work and discovery challenge | Expected raylib.dll functions |
|---|---|---|---:|
| A. [2D Camera Platformer](https://github.com/raysan5/raylib/blob/5.5/examples/core/core_2d_camera_platformer.c) | zlib/libpng, arvyy | Gravity, velocity, collision, zoom, camera interpolation. Five address-taken camera functions selected by an indirect call. Recommended for testing missed functions and callbacks. | 18 |
| B. [Top Down Lights](https://github.com/raysan5/raylib/blob/5.5/examples/shapes/shapes_top_down_lights.c) | zlib/libpng, Jeffery Myers | Edge projection, normalization, shadow volumes, light masks and blend operations. Replay the same random draws, mouse and keyboard input. Largest graphics runtime. | 36 |
| C. [rlgl Solar System](https://github.com/raysan5/raylib/blob/5.5/examples/models/models_rlgl_solar_system.c) | zlib/libpng, Ramon Santamaria | Orbit updates, trigonometry, nested sphere tessellation loops, matrices and per-vertex calls. Useful import throughput test, few source functions. | 25 |

All three headers explicitly identify the licence. The [licence terms](https://github.com/raysan5/raylib/blob/5.5/LICENSE) permit modification and redistribution. Preserve notices in source distributions, credit the original authors accurately and mark modified sources. The scenes use rectangles, circles, generated checkerboard pixels, shadow geometry or generated spheres. Text uses the [built-in font](https://github.com/raysan5/raylib/blob/5.5/src/rtext.c#L159-L171). No separate art, font, sound or music files, DRM checks or services are needed by these sources.

### Import inventory before linking

These are unique direct API references checked against actual i386 DLL exports. They assume USE_LIBTYPE_SHARED and RAYMATH_STATIC_INLINE. The [raylib header](https://github.com/raysan5/raylib/blob/5.5/src/raylib.h#L98-L110) declares the DLL interface. The PE import directory, CRT startup, compiler helpers and exact math imports can be measured only after the chosen link. The same function may be called several times per frame.

* A, B and C each use BeginDrawing, ClearBackground, CloseWindow, DrawText, EndDrawing, InitWindow, SetTargetFPS and WindowShouldClose.
* A additionally uses BeginMode2D, DrawCircleV, DrawRectangleRec, EndMode2D, GetFrameTime, GetMouseWheelMove, GetScreenToWorld2D, GetWorldToScreen2D, IsKeyDown and IsKeyPressed. Math candidates are fminf, fmaxf and sqrtf through Vector2Length.
* B additionally uses BeginTextureMode, CheckCollisionPointRec, CheckCollisionRecs, ColorAlpha, DrawCircle, DrawCircleGradient, DrawFPS, DrawRectangleLines, DrawRectangleRec, DrawTextureRec, DrawTriangleFan, EndTextureMode, GenImageChecked, GetMousePosition, GetRandomValue, GetScreenHeight, GetScreenWidth, IsKeyPressed, IsMouseButtonDown, IsMouseButtonPressed, LoadRenderTexture, LoadTextureFromImage, UnloadImage, UnloadRenderTexture, UnloadTexture, rlDrawRenderBatchActive, rlSetBlendFactors and rlSetBlendMode. Vector2Normalize uses sqrtf and division.
* C additionally uses BeginMode3D, DrawCircle3D, DrawFPS, DrawGrid, EndMode3D, Fade, UpdateCamera, rlBegin, rlCheckRenderBatchLimit, rlColor4ub, rlEnd, rlPopMatrix, rlPushMatrix, rlRotatef, rlScalef, rlTranslatef and rlVertex3f. Math candidates are sinf and cosf.

The official MSVC16 Win32 raylib.dll is COFF-i386, machine 0x14c, 32 bit. Its own static import table has KERNEL32.dll (104), USER32.dll (80), GDI32.dll (13), SHELL32.dll (4) and WINMM.dll (2). These 203 entries are transitive dependencies. They do not all need guest bindings when the host implements the used raylib calls. The corresponding MinGW Win32 archive supplies a static library only. The DLL includes XMM instructions and is outside the proposed translated EXE. This comparison covers the program logic and graphics submissions, with rendering across the import boundary.

### x87 qualification and next gate

The programs use runtime scalar floating point. They do not mandate an instruction set in C. For the chosen EXE use i686, -mfpmath=387, -mno-sse, -mno-sse2, -mno-mmx, -ffp-contract=off and no auto-vectorization. A Clang dry run confirmed the target option selection. Before discovery, require actual x87 arithmetic in the guest update or drawing loop by disassembly and reject an SSE-only build. An x87 ABI return alone is insufficient. Inspect the actual EXE imports. Keep the linker map private until the discovered start set is frozen. Give discovery only the stripped PE with no function exports, COFF symbols or debug data. The previous export-based PE reader cannot score this test.

Inspection commands from the local scratch directory follow. No candidate binary or upstream source is committed.

```sh
for src in core/core_2d_camera_platformer shapes/shapes_top_down_lights models/models_rlgl_solar_system; do
    curl -fsSL "https://raw.githubusercontent.com/raysan5/raylib/5.5/examples/$src.c" -o "${src##*/}.c"
done
curl -fsSL https://github.com/raysan5/raylib/releases/download/5.5/raylib-5.5_win32_msvc16.zip -o msvc.zip
unzip -p msvc.zip '*/lib/raylib.dll' > raylib.dll
llvm-readobj --file-headers --coff-imports --coff-exports raylib.dll
clang --target=i686-pc-windows-msvc -march=i686 -mno-sse -mno-sse2 -mno-mmx -mfpmath=387 -O2 -ffp-contract=off -### -c -x c /dev/null
sha256sum core_2d_camera_platformer.c shapes_top_down_lights.c models_rlgl_solar_system.c msvc.zip raylib.dll
```

```text
82f0bbff1757b42ad6462b8d27196c23eebc414a8172b396e02c5532ed60c05f  core_2d_camera_platformer.c
ab11451869c709b77de19bde8bd3017bd9a02cf695617de37a61d9003b1e2782  shapes_top_down_lights.c
a11f49ac335d6c0254dafd12b94c8fdbae9e1c864fdce36de44a5a801495d30e  models_rlgl_solar_system.c
2b2da0a469f1ecf52b71001a4c990ff2f3c62041f5553c92316628f1fa1bfb5a  msvc.zip
42718533e4dea90fac0f88f67793f36b3cef4d2e03f66777cb1022c3c9f051b8  raylib.dll
```

### B. Top Down Lights, Build 1 original PE smoke test — FAIL on shutdown

Stopped on the first original-process failure. The initial workload completed and raylib closed the window. The program did not terminate normally. The 60-second timeout returned 124. No repair or second attempt, workload increase, discovery, map scoring, translation, frame comparison, speed gate or Build 2 followed. Neither performance gate has a result.

The Win32 build links the stock raylib 5.5 DLL and a benchmark host DLL. measure/lights/prepare.py checks the upstream hash and makes an explicitly marked local modification. The host supplies a frame loop with an address-taken callback, a configurable workload and optional inspection of all active shadow vertices and RGBA screen pixels. The EXE uses masked x87 CW 027F. It has 30 raylib and three benchmark imports. The input uses SetRandomSeed(1234), scripted drags of every active light and no wall-clock FPS label. It retains the five fixed boxes, uses 3–10 pixel random extents instead of 10–100, and reserves a strip for moving lights to avoid rejecting all lights as occluded under load. Capacity is 4096 boxes and 24 lights. Only the baseline of 20 boxes and one active light ran.

Wine was absent from PATH. Local signed Fedora packages supplied Wine 11 WoW64 and SysWOW64 cmd reported x86. EGL logged secondary device probe warnings. The successful OpenGL context reported Intel Iris Xe. The BENCH fields are box count, light count, capture flag, frames, thread CPU in 100 ns units, elapsed ticks and ticks per second. The 90-frame interval after 12 warmups gives 0.444444 ms CPU and 0.631928 ms wall per frame. GetThreadTimes covers the calling thread including host and driver work. The baseline is below 3 ms and is not a speed trial.

The freestanding link uses /entry:main and /nodefaultlib. The disassembly shows a normal retl after CloseWindow. The main thread was already a zombie while input and graphics threads remained alive. A likely explanation is that returning from this raw entry point ended only the calling thread. The harness lacks CRT process shutdown and does not call ExitProcess on success. This diagnosis remains untested. No process was left running after timeout.

Commands from the repository root, using the source and MSVC archive from step 1. The local prefix and binary outputs stay untracked.

```sh
mkdir -p .bench/lights/local .bench/lights/rpms
(
  cd .bench/lights
  dnf --repo=fedora --repo=updates --setopt=metadata_expire=never download --destdir=rpms wine-core.x86_64 wine-core.i686 wine-common.noarch wine-filesystem.noarch
  rpmkeys --checksig rpms/*.rpm
  (cd local && for pkg in ../rpms/*{noarch,x86_64}.rpm; do rpm2cpio "$pkg" | cpio -idm --quiet; done)
  unzip -jo ../pe/shortlist/msvc.zip '*/include/*.h' '*/lib/raylibdll.lib' '*/lib/raylib.dll' '*/LICENSE'
  cp ../../measure/lights/wine.sh .
  timeout 65 bash wine.sh 'C:\windows\syswow64\cmd.exe' /c 'echo %PROCESSOR_ARCHITECTURE%'
)
setsid --fork --wait prlimit --as=3221225472 bash measure/lights/build.sh
cd .bench/lights
BOXES=20 LIGHTS=1 CHECK=0 FRAMES=90 timeout 60 bash wine.sh blind/lights.exe >base.log 2>&1
# During shutdown
ps -T -p 13214 -o pid,tid,stat,etime,wchan:24,comm
```

Selected raw output from the build, headers, base.log, thread snapshot and disassembly

```text
461d51c21f30b7f7f8088d7e445615a831b3be78026025eef48ad341e35ac197  blind/lights.exe
  Machine: IMAGE_FILE_MACHINE_I386 (0x14C)
  SymbolCount: 0
  AddressOfEntryPoint: 0x17F0
    ExportTableRVA: 0x0
    ExportTableSize: 0x0
    DebugRVA: 0x0
  Name: bench.dll
  Name: raylib.dll
x87 arithmetic 42 SIMD 0
INFO:     > Renderer: Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2)
INFO:     > Version:  4.6 (Core Profile) Mesa 25.3.6
BENCH 20 1 0 90 400000 568735 10000000
INFO: Window closed successfully
    PID     TID STAT     ELAPSED WCHAN                    COMMAND
  13214   13214 Zl         00:45 -                        lights.exe
  13214   13219 Sl         00:45 anon_pipe_read           wine_sechost_de
  13214   13221 Sl         00:45 anon_pipe_read           wine_xinput_hid
  13214   13222 SNl        00:45 futex_do_wait            lights.:disk$0
  13214   13223 Sl         00:45 futex_do_wait            lights.exe:sh0
  13214   13233 SNl        00:44 futex_do_wait            lights.:disk$0
  13214   13234 SNl        00:44 futex_do_wait            lights:traceq0
 1001ae8: ff 15 80 31 00 01             calll   *0x1003180
 1001aee: 31 c0                         xorl    %eax, %eax
 1001af0: 83 c4 50                      addl    $0x50, %esp
 1001af3: 5e                            popl    %esi
 1001af4: 5f                            popl    %edi
 1001af5: 5b                            popl    %ebx
 1001af6: 5d                            popl    %ebp
 1001af7: c3                            retl
```

### Build 1 restart — process lifetime checks

The new custom entry calls main (including CloseWindow), then BenchFinish and finally the imported KERNEL32 ExitProcess with the checked status. Captures use checked synchronous writes, FlushFileBuffers and CloseHandle. The final status record is flushed to the redirected log. The original PE is e25a9104143173720036fcb32006579c28a7941ab43f2b01a51ab722e2ce9b50. Its guest contains 42 x87 arithmetic instructions and no SIMD registers. Reproduction uses the previous local Wine setup.

```sh
setsid --fork --wait prlimit --as=3221225472 bash measure/lights/build.sh
python3 measure/lights/trial.py exit
python3 measure/lights/trial.py fail
```

The ten exits completed without timeouts. Each run checked the complete BENCH record, successful CloseWindow message, last FINISH record, process exit status, wineserver wait and no remaining processes with the benchmark WINEPREFIX. The forced test injects 37 at BenchFinish after running the same workload. The terminal record and OS exit code both reported 37. Raw fields follow the baseline order.

```text
exit0 BENCH 20 1 0 90 500000 632516 10000000  exit 0 leftovers 0 ms cpu 0.55556 wall 0.70280
exit1 BENCH 20 1 0 90 500000 602926 10000000  exit 0 leftovers 0 ms cpu 0.55556 wall 0.66992
exit2 BENCH 20 1 0 90 200000 469911 10000000  exit 0 leftovers 0 ms cpu 0.22222 wall 0.52212
exit3 BENCH 20 1 0 90 500000 718393 10000000  exit 0 leftovers 0 ms cpu 0.55556 wall 0.79821
exit4 BENCH 20 1 0 90 300000 501463 10000000  exit 0 leftovers 0 ms cpu 0.33333 wall 0.55718
exit5 BENCH 20 1 0 90 300000 591714 10000000  exit 0 leftovers 0 ms cpu 0.33333 wall 0.65746
exit6 BENCH 20 1 0 90 400000 794511 10000000  exit 0 leftovers 0 ms cpu 0.44444 wall 0.88279
exit7 BENCH 20 1 0 90 400000 665659 10000000  exit 0 leftovers 0 ms cpu 0.44444 wall 0.73962
exit8 BENCH 20 1 0 90 500000 581139 10000000  exit 0 leftovers 0 ms cpu 0.55556 wall 0.64571
exit9 BENCH 20 1 0 90 400000 683161 10000000  exit 0 leftovers 0 ms cpu 0.44444 wall 0.75907
forced BENCH 20 1 0 90 400000 645595 10000000  exit 37 leftovers 0 ms cpu 0.44444 wall 0.71733
```

### Build 1 — calibrated, discovery scored, native PASS, browser correctness FAIL

The stop-on-failure rule applies. No fast or direct Wasm run, speed trials, p95 result or Build 2. Both performance gates remain unchanged (fast ≤5× original and browser p95 ≤33.3 ms). Capture timings include readback and disk I/O and are excluded from both gates.

After the repaired 20-box, one-light baseline, trial.py scale raised both counts. The first qualifying configuration was 768 boxes, 17 active moving lights. The original thread used 3.50 ms/frame across 120 measured frames after 12 warmups. Wall time was 4.48116 ms. Input seed, motion and capture controls are as in the first attempt. All verification runs used the same 24 frame indices starting at zero with overlays on frames 5 and 17. Window size was 800×450.

```text
scale128 BENCH 128 5 0 120 1200000 1587820 10000000  exit 0 leftovers 0 ms cpu 1.00000 wall 1.32318
scale384 BENCH 384 10 0 120 2100000 2961444 10000000  exit 0 leftovers 0 ms cpu 1.75000 wall 2.46787
scale768 BENCH 768 17 0 120 4200000 5377398 10000000  exit 0 leftovers 0 ms cpu 3.50000 wall 4.48116
selected 768 17
```

#### Discovery

The blind working directory contained only lights.exe. The new stripped-image reader rejects exports, COFF symbols, debug directory, TLS, relocations and delay imports. It decodes a fixed pure code section and records evidence from entry, direct calls, immediate code pointers and aligned boundaries after returns or trap padding. The prediction digest was taken before reading the map. Only the separate scorer uses the map. The map has no function flags, so the oracle counts distinct object symbols in CODE including the static callback. The map result was 8 found, 1 missed and 0 false positives. SetupLight follows an indirect jump through the import table, which this heuristic did not consider an end. No map-derived boundary was fed back. All 4736 bytes (1370 decoded instructions including padding) are in the router. A missed start is not evidence of execution or a missing instruction.

```text
prediction SHA256 485572170b4c9b89334667db6ad389571ab4aa3e4f9439026384f5e1b750a76d
map 9 found 8 missed 1 false 0
0x1001000 _entry aligned-after-terminator,entry
0x1001020 _MoveLight aligned-after-terminator
0x1001060 _ComputeShadowVolumeForEdge aligned-after-terminator,direct
0x10011e0 _DrawLightMask aligned-after-terminator,direct
0x1001370 _SetupLight MISSED
0x1001430 _UpdateLight aligned-after-terminator,direct
0x10016c0 _SetupBoxes direct
0x1001810 _main aligned-after-terminator,direct
0x1001b20 _Frame aligned-after-terminator,code-pointer
liveness rounds 3 opaque boundaries 108 direct branches 54 arithmetic writers 158 defined bits 912 dead defined bits 402
shard 0 Counter({'guest bytes': 4736, 'instructions': 1370, 'indirect calls': 77, 'indirect jumps': 2})
TOTAL {'instructions': 1370, 'guest bytes': 4736, 'indirect calls': 77, 'indirect jumps': 2} regions 19 helpers 528 sources 4
pc	bytes	assembly	reason
PE mode fast status elision allowed True
fused {'external continuation': 1, 'instructions': 246, 'calls': 6, 'returns': 3, 'relaxed leaves': 2, 'max depth': 7, 'xmm locals': 0, 'predicates': 1, 'entries': 3}
```

#### Translation and original comparison

The runtime initializes data sections only, using IAT addresses as checked tokens. It generates 35 bindings from the actual PE imports and API declarations, including KERNEL32 ExitProcess, the four bench hooks and 30 raylib functions. Guest calls, the frame callback, IAT tail jumps and return addresses go through the checked router. Unknown targets fault. ExitProcess ends the translated native process or completes the browser test with its status. Both native builds use i386 code in Wine and the same release DLL. The browser host is the official raylib 5.5 prebuilt WebAssembly library (archive SHA256 798b6bea650e78a60fe49f106a15d92ea4e33efd3aa1b3efa34b0438a14bbf2c). No raylib source translation in this build.

The generator can lower FUCOMI to the existing integer-flag comparison on local ST slots. FCHS and FCMOVNE are permitted in strict bodies without disabling other eligible leaves. This assumes host imports do not inspect guest x87 status. Native fast entered relaxed bodies 105511 times in 106539 guest invocations. The other 1028 (0.9649%) include non-specialized functions and guarded fallbacks. That is a call share, not a time share or count of guard failures alone. No direct leaf binding bypasses invoke in this image. PATHS logs hexadecimal guest calls, relaxed entries and host transitions through BenchFinish.

Before comparison the criteria were byte-identical shadow counts and vertices, at most 0.5% of pixels with any RGBA channel difference above 3, and mean absolute channel error ≤0.5 out of 255 in every frame. Native strict and fast passed with identical entire capture hashes. The original and both translated processes exited 0.

```text
BENCH 768 17 1 24 1800000 3825996 10000000
FINISH 0
BENCH 768 17 1 24 6500000 9009126 10000000
PATHS 0001a02b 00000000 000c3b72
FINISH 0
BENCH 768 17 1 24 4400000 6785197 10000000
PATHS 0001a02b 00019c27 000c3b72
FINISH 0
```

#### Strict Wasm failed at frame 0

The fresh Chrome run delivered the complete capture (39,612,000 bytes). Python raised OSError 39 removing a nonempty temporary Chrome profile directory after shutdown, before persisting the result JSON. No device string, final status record or browser path counters were recovered. The runner now saves the JSON on receipt. This logging order change is untested. Comparing the existing capture separately failed on frame 0 with 37,444 of 360,000 pixels above threshold and MAE 1.028055. No rerun. The offline diagnostic below uses only the saved files.

The original draws a 64×64 texture of 32-pixel checks across the whole window. On all 22 non-overlay frames, every pixel above threshold is within the region where repeat and clamp-to-edge addressing predict different checker colors. At (69,12) the original is brown and the WebGL result gray. This suggests texture wrapping. It does not establish the actual GL sampler state. Frames 5 and 17 with debug rectangles and lines also have over 9,000 affected pixels outside that region each. All 24 frames match geometry exactly. No tolerances were changed.

```text
original d04fc559429cf5b99aab4f37e009a970ac3cc5096e36b4962624cb01fd853f56
strict d04fc559429cf5b99aab4f37e009a970ac3cc5096e36b4962624cb01fd853f56
fast d04fc559429cf5b99aab4f37e009a970ac3cc5096e36b4962624cb01fd853f56
web-strict fc7ba7a4585801d52e833433a4b75311279e9f6f556d0342b8708c76f49fb0c1
frame vertices exact_geometry bad_pixels bad_pct mae peak outside_predicted_wrap_difference
0 25316 True 37444 10.40111 1.028055 32 0
first peak at 69 12 [ 72  60  44 255] [ 76  76  76 255]
1 25768 True 36980 10.27222 1.025008 32 0
2 26216 True 36797 10.22139 1.027303 32 0
3 26944 True 37464 10.40667 1.045085 32 0
4 26508 True 38050 10.56944 1.057589 32 0
5 25864 True 48702 13.52833 3.857649 200 9068
6 26364 True 38631 10.73083 1.086404 32 0
7 26848 True 38297 10.63806 1.087481 32 0
8 26248 True 37974 10.54833 1.078358 32 0
9 25808 True 37236 10.34333 1.053348 32 0
10 26296 True 36449 10.12472 1.04019 32 0
11 26780 True 36345 10.09583 1.040703 32 0
12 26576 True 36883 10.24528 1.033492 32 0
13 26236 True 37458 10.405 1.045194 32 0
14 25628 True 37971 10.5475 1.058781 32 0
15 25888 True 38506 10.69611 1.08344 32 0
16 26508 True 38838 10.78833 1.092491 32 0
17 27036 True 47519 13.19972 3.890538 200 9064
18 26328 True 37769 10.49139 1.074968 32 0
19 25852 True 36953 10.26472 1.048388 32 0
20 26324 True 36419 10.11639 1.043051 32 0
21 26780 True 36682 10.18944 1.050799 32 0
22 26712 True 37319 10.36639 1.049547 32 0
23 26468 True 38173 10.60361 1.075068 32 0
vertices 631296
strict PATHS 0001a02b 00000000 000c3b72 guest 106539 relaxed 0 other 106539 other % 100.0 import transitions through BenchFinish 801650
fast PATHS 0001a02b 00019c27 000c3b72 guest 106539 relaxed 105511 other 1028 other % 0.9649 import transitions through BenchFinish 801650
```

#### Build 1 commands

```sh
python3 measure/lights/trial.py scale
root="$PWD"
(cd .bench/lights/blind && "$root/driver-wasm-port/.venv/bin/python" "$root/measure/full/blindpe.py" lights.exe > ../predictions.json && sha256sum ../predictions.json)
python3 measure/lights/score.py
setsid --fork --wait prlimit --as=3221225472 bash measure/lights/generate.sh
driver-wasm-port/.venv/bin/python measure/lights/imports.py
PYTHONPATH=measure/lights python3 -c "from trial import trial,d;trial('original-check',768,17,24,1);(d/'capture.bin').replace(d/'original.bin')"
setsid --fork --wait prlimit --as=3221225472 bash measure/lights/native.sh
python3 measure/lights/compare.py
(cd .bench/lights && curl -fsSL https://github.com/raysan5/raylib/releases/download/5.5/raylib-5.5_webassembly.zip -o web.zip && unzip -jo web.zip '*/lib/libraylib.a')
setsid --fork --wait prlimit --as=6442450944 bash measure/lights/web.sh
python3 measure/lights/browser.py
# Offline only, after the browser runner's cleanup exception
PYTHONPATH=measure/lights python3 -c "from compare import compare;compare('web-strict')"
python3 measure/lights/diagnose.py
```

### Build 1 repair 1 — blind discovery and SetupLight

Original image and inputs unchanged. SetupLight at 0x01001370 follows the indirect tail transfer at 0x01001363 through [0x010031d4] to raylib!EndTextureMode and seven NOPs. The previous reader recognized RET and traps as terminators. It folded this span into DrawLightMask's fusion candidate, which was rejected. The page router still held the out-of-line entry at page3 case 112.

The compiler inlined setup in main. No observed invocation targeted 0x01001370. The generated code in code0000.c page9 starts the first setup at 0x0100194a and page10 handles the loop starting at 0x01001a00. LoadRenderTexture at slot 0x010031ec is called once at 0x01001971 and 16 times at 0x01001a20 (0x01001926 allocates the separate master mask). DrawLightMask at 0x010011e0 is called once at page9 case 213 and 16 times at page10 case 102. The new out-of-line fused body is present but unexecuted. The trace build's full capture matched original.bin byte for byte.

blindpe.py now recognizes absolute JMPs through actual IAT cells, excludes indexed or segment-overridden transfers, and avoids splitting branch continuations through padding. The synthetic regression varies image bases, slots and padding and checks disjoint spans and negative cases. No symbol names or map data in discovery. Froze predictions in the PE-only directory before invoking the independent scorer. The repaired detector recovers 9/9 with no false positives on this PE. This remains heuristic for other images.

```sh
py=$PWD/driver-wasm-port/.venv/bin/python
"$py" measure/full/test_blindpe.py
root=$PWD
(cd .bench/lights/blind && "$py" "$root/measure/full/blindpe.py" lights.exe >../predictions.json && sha256sum ../predictions.json)
python3 measure/lights/score.py
setsid --fork --wait prlimit --as=3221225472 bash measure/lights/generate.sh
"$py" measure/lights/imports.py
MODES=fast TRACE_EDGES=1 setsid --fork --wait prlimit --as=3221225472 bash measure/lights/native.sh
PYTHONPATH=measure/lights python3 -c "from trial import trial;trial('edges',768,17,24,1,exe='fast-edges.exe')"
cmp .bench/lights/{original,capture}.bin
```

Selected raw output. Trace fields are hexadecimal source, destination and invocations. Last PATHS row is the aggregate counter record.

```text
two bases, 6 disjoint span checks and 12 negative cases passed
prediction SHA256 c08edf8d887a67b01f2f199c40598c789dde6f5e1c9b27bd3671e960e7223f35
map 9 found 9 missed 0 false 0
0x1001000 _entry aligned-after-terminator,entry
0x1001020 _MoveLight aligned-after-terminator
0x1001060 _ComputeShadowVolumeForEdge aligned-after-terminator,direct
0x10011e0 _DrawLightMask aligned-after-terminator,direct
0x1001370 _SetupLight aligned-after-import-tail
0x1001430 _UpdateLight aligned-after-terminator,direct
0x10016c0 _SetupBoxes direct
0x1001810 _main aligned-after-terminator,direct
0x1001b20 _Frame aligned-after-terminator,code-pointer
entry	bytes	unit
01001020	62	code0000.c
01001060	370	code0000.c
01001370	182	code0000.c
010016c0	332	code0000.c
PATHS 00000000 01001000 00000001
PATHS 01001000 01001810 00000001
PATHS 010016ae 010011e0 00000198
PATHS 01001866 010016c0 00000001
PATHS 010015bf 01001060 000065a7
PATHS 01001603 01001060 0000cc59
PATHS 0100164b 01001060 00006a27
PATHS 00000000 01001b20 00000018
PATHS 01001c2f 01001430 00000240
PATHS 01001a20 010031ec 00000010
PATHS 01001a66 010011e0 00000010
PATHS 010019d5 010011e0 00000001
PATHS 01001926 010031ec 00000001
PATHS 01001971 010031ec 00000001
PATHS 0001a02b 00019c27 000c3b72
```

### Build 1 repair 2 — draw replay and browser host state

Saved all 24 original and initial strict browser RGB frames, raw absolute RGB differences and 8× visualizations under .bench/lights/images/before (96 PNGs). The raw RGBA captures are retained. All generated files stay local. Replayed the same deterministic frame inputs one draw at a time. On Windows the diagnostic link redirects only the drawing and observation imports in a copy of the original COFF object. On WebGL the same wrappers intercept strict translated host calls. The original PE is unchanged. replay.c flushes and reads actual RGBA from the current framebuffer, records separate RGB and alpha checksums plus blend and texture state, and keeps 14 full readbacks. Checks cover the complete first frame, then screen work up to the first outline and final output of each debug frame. No diagnostics in timed builds.

* Frame 0 matched through check 6382. The first divergent call was DrawTextureRec for the 64×64 checkerboard at check 6383. With nearest min/mag (9728) on both hosts, S and T were REPEAT (10497) on Windows and CLAMP_TO_EDGE (33071) in WebGL. raylib's ES2 path reported no NPOT extension and applied clamp even to this power-of-two image. The rectangle samples far beyond the texture bounds. Setting repeat on image uploads restores the desktop behavior.
* The diagnostic set repeat on the background only for frames 5 and 17. After this single change the background, mask, markers, triangle fans and first filled rectangle matched. The next difference in each was DrawRectangleLines(150,80,40,40) at screen checks 588 and 773 respectively. GL_LINES placed the 41-pixel horizontal runs at y=79,119 on desktop and y=80,120 via ANGLE. Both put vertical edges at x=149,189. The 160 changed pixels were line coverage, including resulting alpha differences over translucent areas. desktop.h uses DrawRectangleLinesEx with one-pixel filled strips over the measured inclusive desktop footprint for positive integer screen-space rectangles. This is a 2D host compatibility rule, not a general transform for rotated geometry.
* The 17 gradient draws and 17 master-mask merges used MIN (32775) with SRC_ALPHA/SRC_ALPHA (770/770), shadow fans used MAX (32776), compositing used ADD (32774) with 770/771. Both RGB and alpha equations agreed. Raw framebuffer alpha was checked before raylib's screenshot conversion. All frame 0 individual masks and merges agreed. The negative-height render-texture sources and final orientation were correct without another flip. The different wrap setting on in-bounds render textures had no measured effect.
* Separately, the non-VAO ES2 batch reset its unused normal attribute to -1 after initialization and tried to bind it on every flush. The initial WebGL state checks saw GL_INVALID_VALUE (1281). The host restores raylib's normal attribute index 2 when unused, after checking for collisions. The corrected replay returned zero GL errors. This was independent of the sampler and line coverage errors.
* After both rendering changes and the attribute fix all 7768 paired color and alpha checks matched, as did the 14 full GPU readbacks. Chrome reported ANGLE on Intel Iris Xe via OpenGL 4.6. Chrome logged GetVSyncParametersIfAvailable warnings. No speed inference from the serialized replay. The browser runner now uses bounded cleanup retries and verifies profile removal.

```sh
python3 measure/lights/images.py web-strict before
setsid --fork --wait prlimit --as=3221225472 bash measure/lights/replay.sh
PYTHONPATH=measure/lights python3 -c "from trial import trial;trial('replay',768,17,18,1,exe='replay.exe')"
MODES="replay repaired" setsid --fork --wait prlimit --as=6442450944 bash measure/lights/web.sh
PYTHONPATH=measure/lights python3 -c "from browser import browser;browser('replay','web-draws',True,18)"
python3 measure/lights/read_draws.py
PYTHONPATH=measure/lights python3 -c "from browser import browser;browser('repaired','fixed-draws',True,18)"
python3 measure/lights/read_draws.py fixed-draws.bin
```

Raw replay results. GL tuples give RGB equation, alpha equation, source and destination RGB factors, then error. The two runs follow in order.

```text
frame 0 6405 checks {'clear': 19, 'gradient': 17, 'fan': 6329, 'mask': 18, 'background': 1, 'circle': 17, 'text': 3, 'end': 1}
rgb different 23 first [(6383, 'background', 1)]
alpha different 0 first []
GL clear (32774, 32774, 770, 771, 0) (32774, 32774, 770, 771, 0) 19
GL gradient (32775, 32775, 770, 770, 0) (32775, 32775, 770, 770, 1281) 17
GL fan (32776, 32776, 770, 770, 0) (32776, 32776, 770, 770, 1281) 6329
GL mask (32775, 32775, 770, 770, 0) (32775, 32775, 770, 770, 1281) 17
GL background (32774, 32774, 770, 771, 0) (32774, 32774, 770, 771, 1281) 1
GL mask (32774, 32774, 770, 771, 0) (32774, 32774, 770, 771, 1281) 1
GL circle (32774, 32774, 770, 771, 0) (32774, 32774, 770, 771, 1281) 17
GL text (32774, 32774, 770, 771, 0) (32774, 32774, 770, 771, 1281) 3
GL end (32774, 32774, 770, 771, 0) (32774, 32774, 770, 771, 0) 1
2 gradient peak [0 0 0 0] different 0 over3 0
6383 background peak [ 4 17 33  0] different 179008 over3 179008
mag min S T (9728, 9728, 10497, 10497) (9728, 9728, 33071, 33071)
6384 mask peak [ 4 17 33  0] different 41502 over3 40672
mag min S T (9728, 9728, 10497, 10497) (9728, 9728, 33071, 33071)
6405 end peak [ 4 16 32  0] different 38274 over3 37444
frame 5 589 checks {'clear': 1, 'background': 1, 'mask': 1, 'circle': 17, 'fan': 566, 'fill': 1, 'outline': 1, 'end': 1}
rgb different 2 first [(588, 'outline', 1)]
alpha different 1 first [(589, 'end', 1)]
2 background peak [0 0 0 0] different 0 over3 0
mag min S T (9728, 9728, 10497, 10497) (9728, 9728, 10497, 10497)
3 mask peak [0 0 0 0] different 0 over3 0
mag min S T (9728, 9728, 10497, 10497) (9728, 9728, 33071, 33071)
587 fill peak [0 0 0 0] different 0 over3 0
588 outline peak [200  51  83   0] different 160 over3 160
rect (150, 80, 40, 40)
blue pixels 160 rows [(np.int64(-1), 41), (np.int64(39), 41), (np.int64(0), 2)] cols [(np.int64(-1), 41), (np.int64(39), 41), (np.int64(0), 2)]
blue pixels 160 rows [(np.int64(0), 41), (np.int64(40), 41), (np.int64(1), 2)] cols [(np.int64(-1), 41), (np.int64(39), 41), (np.int64(0), 2)]
589 end peak [200  66 160  64] different 18713 over3 18713
frame 17 774 checks {'clear': 1, 'background': 1, 'mask': 1, 'circle': 17, 'fan': 751, 'fill': 1, 'outline': 1, 'end': 1}
rgb different 2 first [(773, 'outline', 1)]
alpha different 2 first [(773, 'outline', 1)]
2 background peak [0 0 0 0] different 0 over3 0
mag min S T (9728, 9728, 10497, 10497) (9728, 9728, 10497, 10497)
3 mask peak [0 0 0 0] different 0 over3 0
mag min S T (9728, 9728, 10497, 10497) (9728, 9728, 33071, 33071)
772 fill peak [0 0 0 0] different 0 over3 0
773 outline peak [200  51 110  45] different 160 over3 160
rect (150, 80, 40, 40)
blue pixels 160 rows [(np.int64(-1), 41), (np.int64(39), 41), (np.int64(0), 2)] cols [(np.int64(-1), 41), (np.int64(39), 41), (np.int64(0), 2)]
blue pixels 160 rows [(np.int64(0), 41), (np.int64(40), 41), (np.int64(1), 2)] cols [(np.int64(-1), 41), (np.int64(39), 41), (np.int64(0), 2)]
774 end peak [200  66 160  64] different 18707 over3 18707
frame 0 6405 checks {'clear': 19, 'gradient': 17, 'fan': 6329, 'mask': 18, 'background': 1, 'circle': 17, 'text': 3, 'end': 1}
rgb different 0 first []
alpha different 0 first []
GL clear (32774, 32774, 770, 771, 0) (32774, 32774, 770, 771, 0) 19
GL gradient (32775, 32775, 770, 770, 0) (32775, 32775, 770, 770, 0) 17
GL fan (32776, 32776, 770, 770, 0) (32776, 32776, 770, 770, 0) 6329
GL mask (32775, 32775, 770, 770, 0) (32775, 32775, 770, 770, 0) 17
GL background (32774, 32774, 770, 771, 0) (32774, 32774, 770, 771, 0) 1
GL mask (32774, 32774, 770, 771, 0) (32774, 32774, 770, 771, 0) 1
GL circle (32774, 32774, 770, 771, 0) (32774, 32774, 770, 771, 0) 17
GL text (32774, 32774, 770, 771, 0) (32774, 32774, 770, 771, 0) 3
GL end (32774, 32774, 770, 771, 0) (32774, 32774, 770, 771, 0) 1
2 gradient peak [0 0 0 0] different 0 over3 0
6383 background peak [0 0 0 0] different 0 over3 0
mag min S T (9728, 9728, 10497, 10497) (9728, 9728, 10497, 10497)
6384 mask peak [0 0 0 0] different 0 over3 0
mag min S T (9728, 9728, 10497, 10497) (9728, 9728, 33071, 33071)
6405 end peak [0 0 0 0] different 0 over3 0
frame 5 589 checks {'clear': 1, 'background': 1, 'mask': 1, 'circle': 17, 'fan': 566, 'fill': 1, 'outline': 1, 'end': 1}
rgb different 0 first []
alpha different 0 first []
2 background peak [0 0 0 0] different 0 over3 0
mag min S T (9728, 9728, 10497, 10497) (9728, 9728, 10497, 10497)
3 mask peak [0 0 0 0] different 0 over3 0
mag min S T (9728, 9728, 10497, 10497) (9728, 9728, 33071, 33071)
587 fill peak [0 0 0 0] different 0 over3 0
588 outline peak [0 0 0 0] different 0 over3 0
rect (150, 80, 40, 40)
blue pixels 160 rows [(np.int64(-1), 41), (np.int64(39), 41), (np.int64(0), 2)] cols [(np.int64(-1), 41), (np.int64(39), 41), (np.int64(0), 2)]
blue pixels 160 rows [(np.int64(-1), 41), (np.int64(39), 41), (np.int64(0), 2)] cols [(np.int64(-1), 41), (np.int64(39), 41), (np.int64(0), 2)]
589 end peak [0 0 0 0] different 0 over3 0
frame 17 774 checks {'clear': 1, 'background': 1, 'mask': 1, 'circle': 17, 'fan': 751, 'fill': 1, 'outline': 1, 'end': 1}
rgb different 0 first []
alpha different 0 first []
2 background peak [0 0 0 0] different 0 over3 0
mag min S T (9728, 9728, 10497, 10497) (9728, 9728, 10497, 10497)
3 mask peak [0 0 0 0] different 0 over3 0
mag min S T (9728, 9728, 10497, 10497) (9728, 9728, 33071, 33071)
772 fill peak [0 0 0 0] different 0 over3 0
773 outline peak [0 0 0 0] different 0 over3 0
rect (150, 80, 40, 40)
blue pixels 160 rows [(np.int64(-1), 41), (np.int64(39), 41), (np.int64(0), 2)] cols [(np.int64(-1), 41), (np.int64(39), 41), (np.int64(0), 2)]
blue pixels 160 rows [(np.int64(-1), 41), (np.int64(39), 41), (np.int64(0), 2)] cols [(np.int64(-1), 41), (np.int64(39), 41), (np.int64(0), 2)]
774 end peak [0 0 0 0] different 0 over3 0
matched 7768 RGB/alpha check pairs and 14 full readbacks
```

### Build 1 repair 3 — ordinary strict and fast browser correctness PASS

All 24 frames in each mode matched the original geometry, ordering and pixels byte for byte. Input is unchanged. The existing ≤0.5% pixels above 3 levels and mean absolute channel error ≤0.5 thresholds are unchanged. The comparison includes both debug overlays. These are standard builds without replay flushing. Strict and fast ran in separate visible Chrome processes with fresh profiles. Each frame verifies the guest frame index, viewport, visible state, drawing buffer size, current framebuffer, context health and GPU readback. Browser profile removal completed in both runs. The raw captures and 96 PNGs per build are local under .bench/lights (images/strict and images/fast). The speed builds use these same modules with capture disabled.

```sh
setsid --fork --wait prlimit --as=3221225472 bash measure/lights/native.sh
setsid --fork --wait prlimit --as=6442450944 bash measure/lights/web.sh
python3 measure/lights/browser.py
python3 measure/lights/images.py fixed-strict strict
python3 measure/lights/images.py fixed-fast fast
sha256sum .bench/lights/{blind/lights.exe,fast.exe,web/{strict,fast,direct}.wasm}
```

```text
fixed-strict GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 106539 0 801650
fixed-strict completed 24 visible, profile removed
fixed-strict 24 frames 631296 identical vertices, worst fraction/MAE/peak 0.0 0.0 0.0 sha256 d04fc559429cf5b99aab4f37e009a970ac3cc5096e36b4962624cb01fd853f56
fixed-fast GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 106539 105511 801650
fixed-fast completed 24 visible, profile removed
fixed-fast 24 frames 631296 identical vertices, worst fraction/MAE/peak 0.0 0.0 0.0 sha256 d04fc559429cf5b99aab4f37e009a970ac3cc5096e36b4962624cb01fd853f56
e25a9104143173720036fcb32006579c28a7941ab43f2b01a51ab722e2ce9b50  .bench/lights/blind/lights.exe
c55e8c4fcbe65c070cde79eaee7520cb671c2f3c821e8bf84f66e42e47c3d039  .bench/lights/fast.exe
e10d421536f231309170a747b2ca0ffe46310b2e6e892220e4035882cf1d4526  .bench/lights/web/strict.wasm
b38f045741e5200282621059375099ea904339d6cfe725e5d50e2998077a9e1b  .bench/lights/web/fast.wasm
7cf368df390bba3bd7ecb91db34800a752b0c7c189066081edae286a45f6b331  .bench/lights/web/direct.wasm
```

### Build 1 repair 4 — FAIL, stopped at trial 2

Steps 1–3 passed. Trial 2 missed the unchanged ≤5× original gate. Its original elapsed time was 4.6873175 ms/frame, so the limit was 23.4365875 ms. Fast Wasm averaged 23.4430417 ms (5.00137694×), 0.0064542 ms over. No rounding to a pass, no retry, no third trial and no Build 2. Fast Wasm p95 was within 33.3 ms in the two completed trials only.

| Trial | Original thread CPU ms | Original elapsed ms | Native fast elapsed ms | Direct Wasm active ms | Fast Wasm active ms | Fast Wasm/original elapsed | Fast browser interval p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4.00000 | 4.88709 | 16.67981 | 12.53254 | 22.37604 | 4.57860× | 26.950 |
| 2 | 3.58333 | 4.68732 | 16.74719 | 133.46829 | 23.44304 | 5.00138× | 30.110 |

The runner uses mean elapsed work per frame for the 5× comparison. Windows uses QPC around the full frame loop. Browser active time includes tick, rendering and a synchronous one-pixel read from the completed default framebuffer. The original has no equivalent readback in timed mode. The ratio therefore includes the extra browser verification cost. The separate interval measurement continues through the next requestAnimationFrame callback. It measures application cadence, not physical scanout. P95 uses the 114th sorted interval of 120. Thread CPU is reported separately because browser active elapsed time includes GPU waiting. Relative to original CPU alone those elapsed ratios were 5.59401× and 6.54224×.

The workload was 768 boxes and 17 moving lights, 12 warmup frames followed by the same 120 timed inputs on all targets. Capture and debug display were off. Every Chrome run used a fresh profile with ANGLE and Intel Mesa. Each validated 132 visible, full-size frames with ordered guest callbacks and GPU readback. All four profiles were removed. The direct Wasm build served as a timing reference only. In trial 2 its median interval was 16.7775 ms but eight active samples exceeded one second and its interval p95 was 1007.02 ms. The cause is unknown. Those samples remain in the result and do not enter the fast/original ratio. Timed native and browser fast path totals matched, including warmup. Of 584233 guest calls, 578669 entered relaxed bodies and 5564 used other paths (0.9524%). This includes functions without a specialization.

Command run once with no retries. The frame samples are in [measure/lights/build1-times.csv](measure/lights/build1-times.csv). The local [comparison archive](.bench/lights/comparison-images.zip) contains all 288 before and after PNGs. The stdout log below ends at the failing ratio. The originating command session was unavailable after the interruption. The recorded input counters and raw samples independently confirm the failure.

```sh
set -o pipefail
python3 -u measure/lights/speed.py | tee .bench/lights/timing.txt
```

```text
blind/lights.exe e25a9104143173720036fcb32006579c28a7941ab43f2b01a51ab722e2ce9b50
fast.exe c55e8c4fcbe65c070cde79eaee7520cb671c2f3c821e8bf84f66e42e47c3d039
web/fast.wasm b38f045741e5200282621059375099ea904339d6cfe725e5d50e2998077a9e1b
web/direct.wasm 7cf368df390bba3bd7ecb91db34800a752b0c7c189066081edae286a45f6b331
speed1-original BENCH 768 17 0 120 4800000 5864511 10000000  exit 0 leftovers 0 ms cpu 4.00000 wall 4.88709
speed1-native BENCH 768 17 0 120 19300000 20015771 10000000  exit 0 leftovers 0 ms cpu 16.08333 wall 16.67981
guest 584233 relaxed 578669 other 5564 other 0.9524% imports 4358236
speed1-direct GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6)
speed1-direct completed 132 visible, profile removed
speed1-direct mean active 12.53254 active p95 17.71500 mean interval 16.67754 interval p95 18.00500 max 21.37500
speed1-fast GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 584233 578669 4358236
speed1-fast completed 132 visible, profile removed
guest 584233 relaxed 578669 other 5564 other 0.9524% imports 4358236
speed1-fast mean active 22.37604 active p95 26.66000 mean interval 22.76033 interval p95 26.95000 max 32.12500
trial 1 native CPU/CPU 4.02083x native wall/wall 3.41303x fast Wasm active/original wall 4.57860x active/original CPU 5.59401x active/direct 1.78544x
speed2-original BENCH 768 17 0 120 4300000 5624781 10000000  exit 0 leftovers 0 ms cpu 3.58333 wall 4.68732
speed2-native BENCH 768 17 0 120 19400000 20096629 10000000  exit 0 leftovers 0 ms cpu 16.16667 wall 16.74719
guest 584233 relaxed 578669 other 5564 other 0.9524% imports 4358236
speed2-direct GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6)
speed2-direct completed 132 visible, profile removed
speed2-direct mean active 133.46829 active p95 1006.73000 mean interval 138.18171 interval p95 1007.02000 max 2005.80000
speed2-fast GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 584233 578669 4358236
speed2-fast completed 132 visible, profile removed
guest 584233 relaxed 578669 other 5564 other 0.9524% imports 4358236
speed2-fast mean active 23.44304 active p95 29.38500 mean interval 23.90979 interval p95 30.11000 max 33.87000
trial 2 native CPU/CPU 4.51163x native wall/wall 3.57287x fast Wasm active/original wall 5.00138x active/original CPU 6.54224x active/direct 0.17565x
```

### Build 1 decision — FAIL, waived by the user for Build 2 only

Trial 2's fast Wasm / original elapsed ratio was 5.00138× against the unchanged 5× limit. The failure stands. No retry or third trial. The user authorized Build 2 after investigating the direct Wasm stalls. A direct-only diagnostic cannot replace any gate sample. Build 2 retains both limits, at most 5× original in every trial and browser p95 at most 33.3 ms.

### Direct-only stall diagnostic — Build 1 result unchanged

The repeatable cause is background presentation stalling synchronous WebGL verification. A temporary fullscreen Wayland surface covered the X11 Chrome window for 12 seconds. Chrome reported the document visible throughout, including while unfocused. The same direct module then produced the distinctive one- and two-second active times with sub-millisecond waits after active work. In the control the pauses were inside readPixels and getError. The longest readPixels took 2010.295 ms. The final delayed getError returned as focus came back. A smaller overlay that did not take focus produced no such pauses. All runs used the same Intel GPU, 12 warmup and 120 measured frames.

This is a controlled reproduction. The old run has no per-call or focus trace to identify the covering window or attribute individual old samples with certainty. It recorded eight active times over 1000 ms, two more just under 1000 ms and a final 728.885 ms in frames 47–59. The interval minus active time was only 0.26–0.91 ms for these eleven frames. The kernel journal had no events in the trial window. The user journal reported 3.090 CPU seconds for that Chrome scope over 17.676 seconds of wall time. Those data support waiting. They alone cannot distinguish GC from a GPU wait. The diagnostic times below measure the latter directly. Retain all original samples and use focus checks in addition to visibility for future measurements.

The unobstructed repeat had zero stalls and p95 interval 19.015 ms. It is diagnostic only. Commands and unfiltered output follow. The original samples remain in build1-times.csv. The three new CSV files include all measured frames. Timestamps are page-relative milliseconds. The event log includes all wrapped calls taking over 25 ms.

```sh
journalctl -k --since @1798402860 --until @1798402898
journalctl --since @1798402860 --until @1798402898 -o short-unix | grep Chrome-24718
python3 measure/lights/stalls.py covered
python3 measure/lights/stalls.py occluded
python3 measure/lights/stalls.py visible
python3 measure/lights/stalls.py report speed2-direct diagnostic-covered diagnostic-occluded diagnostic-visible
```

```text
-- No entries --
1798402871.103251 fedora systemd[3120]: Started app-com.google.Chrome-24718.scope.
1798402888.778857 fedora systemd[3120]: app-com.google.Chrome-24718.scope: Consumed 3.090s CPU time, 181.1M memory peak.
speed2-direct 120 active mean 133.46829 p95 1006.73000 interval p95 1007.02000 max 2005.80000 active >1s 8
47 1988.135 1988.695 0.56
48 1009.875 1010.345 0.47
49 2005.54 2005.8 0.26
50 2001.89 2002.28 0.39
52 993.705 994.08 0.375
53 1008.5 1008.795 0.295
54 995.665 996.575 0.91
55 2001.925 2002.21 0.285
56 1003.15 1003.735 0.585
58 1006.73 1007.02 0.29
59 728.885 729.5 0.615
diagnostic-covered 120 active mean 12.33450 p95 17.23000 interval p95 18.14000 max 22.61000 active >1s 0
events [[217.59499999997206, 'focus', 'visible'], [217.61999999999534, 'focus', 'visible'], [224.80499999999302, 'pageshow', 'visible']]
diagnostic-occluded 120 active mean 110.05579 p95 997.03000 interval p95 997.58000 max 2014.37000 active >1s 6
events [[194.5100000000093, 'focus', 'visible'], [194.72000000003027, 'focus', 'visible'], [207.8850000000093, 'pageshow', 'visible'], [1437.890000000014, 'blur', 'visible'], [1653.7700000000186, 'readPixels', 993.25, 68], [2651.0950000000303, 'readPixels', 1000.5249999999651, 69], [3651.640000000014, 'getError', 993.6699999999837, 69], [4648.515000000014, 'readPixels', 2010.2949999999837, 70], [6671.835000000021, 'getError', 991.7550000000047, 71], [7678.975000000035, 'readPixels', 1999.9649999999674, 73], [9690.934999999998, 'getError', 991.4150000000373, 74], [10700.51000000001, 'readPixels', 1995.0900000000256, 76], [12707.900000000023, 'getError', 786.8899999999558, 77], [13495.320000000007, 'focus', 'visible'], [13519.655000000028, 'readPixels', 28.824999999953434, 79]]
68 997.03 997.58 0.55 0 1650.66 3.06 3.11 993.25
69 1997.05 1997.7 0.65 0 2648.255 2.815 2.84 1000.525
70 2013.385 2014.37 0.985 0 4645.96 2.525 2.555 2010.295
71 1003.245 1003.855 0.61 0 6660.32 2.995 3.025 8.48
73 2003.39 2003.72 0.33 0 7675.985 2.965 2.99 1999.965
74 1002.635 1003.165 0.53 0 9679.715 3.62 3.645 7.575
76 1997.95 1998.345 0.395 0 10698.125 2.365 2.385 1995.09
77 798.34 799.02 0.68 0 12696.475 2.835 2.865 8.56
diagnostic-visible 120 active mean 12.58304 p95 18.67500 interval p95 19.01500 max 34.06500 active >1s 0
events [[197.2050000000163, 'focus', 'visible'], [197.23500000004424, 'focus', 'visible'], [214.74499999999534, 'pageshow', 'visible']]
```

### Build 2 — original static PE and reference capture

The original runs under the existing standalone 32-bit Wine setup. The guest uses raylib 5.5 from the pinned upstream source files in measure/lights2/raylib.sha256. It links the example, rshapes, rlgl ES2, raymath, rprand, and the needed functions from rcore, rtext (including the built-in font) and rtextures. prepare.py selects these at source build time. The custom fixed-size platform handles initialization, external frame control and teardown. EndDrawing flushes the guest batch before swapping. The guest uses a bounded allocation arena and freestanding trigonometry for the range used by raylib's circles. The direct build must share those sources. No raylib DLL, CRT or imported math. The host supplies WGL, the window, 62 GL symbols, process exit and the benchmark interface for input, callback timing and capture. Both shader generation and GL submission are in the PE. The host captures the default framebuffer after a guest flush, with vertical flip and opaque alpha as in raylib's screen capture.

Same seed 1234, 768 boxes, 17 moving lights, 800×450 and the same deterministic input and overlay sequence. The 3 ms CPU calibration passed without raising counts further. The Build 2 original is the reference for both translations. Shadow vertices agree with the prior DLL capture. The fixed GLES2 configuration and the previous desktop renderer do not give interchangeable reference images. The prior reference differs by up to 10.788333% of pixels over 3, MAE 1.09249 and peak 32. This is a cross-build observation, separate from each translation's comparison against its own PE. Retain the per-frame tolerance of at most 0.5% over 3 and MAE at most 0.5. Wine logged EGL initialization warnings on the NVIDIA adapter and selected Mesa Intel Iris Xe. Each frame passed the host GL error check. All 24 captured images are distinct.

```sh
setsid --fork --wait prlimit --as=6442450944 bash measure/lights2/build.sh
python3 -u measure/lights2/original.py
```

```text
config.h: OK
raylib.h: OK
raymath.h: OK
rlgl.h: OK
utils.h: OK
rcore.c: OK
rshapes.c: OK
rtext.c: OK
rtextures.c: OK
external/rprand.h: OK
GL imports 62 other ['BenchConfig', 'BenchFinish', 'BenchInspect', 'BenchLoop', 'ExitProcess', 'PlatformClose', 'PlatformOpen', 'PlatformSwap']
  Machine: IMAGE_FILE_MACHINE_I386 (0x14C)
  SymbolCount: 0
  Name: kernel32.dll
  Name: window.dll
x87 arithmetic 590 SIMD 0
47a1cb96cea3ff0b030ad92f0abd94f82b59ba46c4bdb0ab685b58ed7db782bd  blind/lights.exe
1256633c1c192c06969b2d28959fd06c81ac7fe120a138b3c94c97e5c904f654  window.dll
calibrate-768 BENCH 768 17 0 120 4100000 5749911 10000000  exit 0 leftovers 0 ms cpu 3.41667 wall 4.79159
selected 768 17
original-check BENCH 768 17 1 24 1500000 3142914 10000000  exit 0 leftovers 0 ms cpu 6.25000 wall 13.09548
original 97f12b64e668d07cb3f1179f751328cae86336c81ffbfa76e7cc749f1f9f8dc8 39612000 bytes
frames 24 vertices 631296
vs Build 1 original geometry True
unique images 24
vs prior reference pixel differences (fraction >3, MAE, max), maxima over 24 [ 0.10788333  1.09249097 32.        ]
```

### Build 2 — blind discovery, two merged entries, stopped before translation

Discovery failed to separate two real functions. It found 92 of 94 distinct linker-map code addresses, missed 2 and reported 0 false positives. The fixed PE was the only file in the discovery working directory. The unmodified standalone detector read 31,657 bytes and decoded 9,295 instructions. COFF symbol count and symbol table pointer were zero. The detector rejects exports and debug directories. The script hashed the predictions before invoking the map scorer and verified the digest afterwards. The oracle counts distinct object code addresses, including static callbacks. It excludes imported symbols and source functions without an out-of-line body. Identical code folding was disabled.

The detector clears a prospective boundary whenever a branch enters that address, to avoid splitting a local continuation. Both misses have incoming unconditional jumps after the callers restore their stacks, with no direct CALL to provide independent entry evidence. Their separate bodies are visible below. The Frame callback itself was found from its code pointer. The outgoing IAT jump in EndDrawing reaches PlatformSwap. The following CloseWindow entry was recognized. This is a merge in the inferred function ranges, not linker folding or missing decoded bytes. No discovered boundary was changed using the map.

Stopped on the merged entries per the stop-on-failure instruction. No code generation, translated correctness tests, direct or translated speed trials, host-time split or tuning for Build 2. Neither speed gate has been evaluated. The original calibration is not a speed trial.

```sh
bash measure/lights2/discover.sh
driver-wasm-port/.venv/bin/python measure/lights2/audit.py
```

```text
prediction SHA256 e11d9a35430edd1dd0bc15c1e00b1d755e4a3cc78682b63aaa8def2164458e90
map 94 found 92 missed 2 false 0
0x1001000 _entry aligned-after-terminator,entry
0x1001020 _ComputeShadowVolumeForEdge aligned-after-terminator,direct
0x10011a0 _DrawLightMask aligned-after-terminator,direct
0x1001320 _UpdateLight aligned-after-terminator,direct
0x10015b0 _SetupBoxes aligned-after-terminator,direct
0x1001700 _main aligned-after-terminator,direct
0x1001a00 _Frame aligned-after-terminator,code-pointer
0x10021a0 _GetScreenWidth direct
0x10021b0 _GetScreenHeight aligned-after-terminator,direct
0x10021c0 _ClearBackground aligned-after-terminator,direct
0x10021f0 _BeginDrawing aligned-after-terminator,direct
0x10022f0 _BeginTextureMode aligned-after-terminator,direct
0x10023b0 _EndTextureMode direct
0x1002540 _SetRandomSeed aligned-after-terminator,direct
0x10026e0 _GetRandomValue aligned-after-terminator,direct
0x1002770 _InitWindow aligned-after-terminator,direct
0x10029d0 _EndDrawing MISSED
0x10029e0 _CloseWindow aligned-after-import-tail,direct
0x1002a00 _rlMatrixMode aligned-after-import-tail,direct
0x1002a30 _rlLoadIdentity aligned-after-terminator,direct
0x1002ab0 _rlMatrixMultiply aligned-after-terminator,direct
0x1002d90 _rlMultMatrixf aligned-after-terminator,direct
0x1002e90 _rlOrtho aligned-after-terminator,direct
0x1003090 _rlViewport aligned-after-terminator,direct
0x10030a0 _rlBegin aligned-after-import-tail,direct
0x10031e0 _rlDrawRenderBatch aligned-after-terminator,direct
0x1004130 _rlEnd direct
0x1004150 _rlVertex3f aligned-after-terminator,direct
0x1004490 _rlVertex2f aligned-after-terminator,direct
0x10044c0 _rlTexCoord2f aligned-after-terminator,direct
0x10044e0 _rlNormal3f aligned-after-terminator,direct
0x10045a0 _rlColor4ub aligned-after-terminator,direct
0x10045d0 _rlSetTexture aligned-after-terminator,direct
0x1004730 _rlEnableFramebuffer aligned-after-terminator,direct
0x1004750 _rlDisableFramebuffer aligned-after-terminator,direct
0x1004770 _rlClearColor aligned-after-terminator,direct
0x10047e0 _rlClearScreenBuffers MISSED
0x10047f0 _rlSetBlendMode aligned-after-terminator,direct
0x10048f0 _rlSetBlendFactors aligned-after-terminator,direct
0x1004930 _rlglInit aligned-after-terminator,direct
0x1004fa0 _rlLoadTexture aligned-after-terminator,direct
0x10056d0 _rlLoadRenderBatch aligned-after-terminator,direct
0x1005b80 _rlglClose aligned-after-terminator,direct
0x1005c40 _rlUnloadRenderBatch aligned-after-terminator,direct
0x1005d90 _rlSetFramebufferWidth aligned-after-terminator,direct
0x1005da0 _rlSetFramebufferHeight aligned-after-terminator,direct
0x1005db0 _rlGetShaderIdDefault aligned-after-terminator,direct
0x1005dc0 _rlGetShaderLocsDefault aligned-after-terminator,direct
0x1005dd0 _rlDrawRenderBatchActive aligned-after-terminator,direct
0x1005de0 _rlLoadTextureDepth aligned-after-terminator,direct
0x1005f30 _rlUnloadTexture aligned-after-terminator,direct
0x1005f50 _rlLoadFramebuffer aligned-after-terminator,direct
0x1005f80 _rlUnloadFramebuffer aligned-after-terminator,direct
0x1006040 _rlFramebufferAttach aligned-after-terminator,direct
0x1006140 _rlFramebufferComplete aligned-after-terminator,direct
0x1006180 _rlCompileShader aligned-after-terminator,direct
0x1006230 _rlLoadShaderProgram aligned-after-terminator,direct
0x1006350 _ArenaAlloc aligned-after-terminator,direct
0x1006380 _ArenaZero aligned-after-terminator,direct
0x10063d0 _ArenaFree aligned-after-terminator,direct
0x10063f0 _memcpy aligned-after-terminator,direct
0x1006420 _abs aligned-after-terminator,direct
0x1006430 _fabsf aligned-after-terminator,direct
0x1006440 _sinf aligned-after-terminator,direct
0x1006540 _cosf aligned-after-terminator,direct
0x1006640 _ceilf aligned-after-terminator,direct
0x10066a0 _powf aligned-after-terminator,direct
0x10066c0 _acosf aligned-after-terminator,direct
0x1006750 _SetShapesTexture aligned-after-terminator,direct
0x1006820 _DrawCircle aligned-after-terminator,direct
0x1006880 _DrawCircleSector aligned-after-terminator,direct
0x1006ed0 _DrawCircleGradient aligned-after-terminator,direct
0x10070c0 _DrawRectanglePro aligned-after-terminator,direct
0x10073c0 _DrawRectangleRec aligned-after-terminator,direct
0x1007410 _DrawRectangleLinesEx aligned-after-terminator,direct
0x10075b0 _DrawTriangleFan aligned-after-terminator,direct
0x1007780 _CheckCollisionPointRec aligned-after-terminator,direct
0x10077d0 _CheckCollisionRecs aligned-after-terminator,direct
0x1007820 _LoadFontDefault aligned-after-terminator,direct
0x1007b60 _UnloadFontDefault aligned-after-terminator,direct
0x1007c10 _GetFontDefault aligned-after-terminator,direct
0x1007c30 _DrawText aligned-after-terminator,direct
0x1007cd0 _DrawTextEx aligned-after-terminator,direct
0x10080b0 _GetCodepointNext aligned-after-terminator,direct
0x10081e0 _UnloadImage aligned-after-terminator,direct
0x10081f0 _GenImageChecked aligned-after-terminator,direct
0x10082d0 _ImageFromImage aligned-after-terminator,direct
0x10084a0 _LoadTextureFromImage aligned-after-terminator,direct
0x1008510 _LoadRenderTexture aligned-after-terminator,direct
0x1008620 _UnloadTexture aligned-after-terminator,direct
0x1008640 _UnloadRenderTexture aligned-after-terminator,direct
0x1008670 _DrawTextureRec aligned-after-terminator,direct
0x1008760 _DrawTexturePro aligned-after-terminator,direct
0x1008b30 _ColorAlpha aligned-after-terminator,direct
/home/maqa/Driver - San Francisco/.bench/lights2/predictions.json: OK
_EndDrawing 0x010029d0 inside candidate _InitWindow [0x01002770,0x010029e0)
  from _Frame 0x0100219b jmp near ptr 010029D0h
  0x010029d0 call 01005DD0h _rlDrawRenderBatchActive
  0x010029d5 jmp dword ptr ds:[100AB5Ch] PlatformSwap
_rlClearScreenBuffers 0x010047e0 inside candidate _rlClearColor [0x01004770,0x010047f0)
  from _ClearBackground 0x010021e2 jmp near ptr 010047E0h
  0x010047e0 push 4100h
  0x010047e5 call dword ptr ds:[100AB98h] glClear
  0x010047eb add esp,4
  0x010047ee ret
```

### Build 2 — direct tail discovery repair

One general rule on the unchanged PE. Require a unique unconditional direct edge crossing an existing candidate boundary, a consistent entry-relative ESP of zero at the jump, no preceding fall-through across padding and alignment or padding evidence. Reject ambiguous stack writes, inconsistent joins, local and shared targets, crossing branches and data references that could be switch cases. Calls are modeled under the standalone caller-cleanup convention. This is a conservative heuristic for this frontend. It cannot distinguish every possible compiler layout. The page router remains independent of proposed function boundaries.

Only lights.exe was in the input directory. The predictions were frozen and hashed before the separate map scorer ran. Both missing entries are now separate. No remaining merges or false splits in this oracle.

```sh
driver-wasm-port/.venv/bin/python measure/full/test_blindpe.py
bash measure/lights2/discover.sh
```

```text
two bases, 6 disjoint span checks and 12 negative cases passed
two bases, 4 direct tails and 16 negative checks passed
prediction SHA256 f4b9830c524acb276dfb971d451eccaf67400c4b19ef90eff05066dc4f86ecd4
map 94 found 94 missed 0 false 0
0x1001000 _entry aligned-after-terminator,entry
0x1001020 _ComputeShadowVolumeForEdge aligned-after-terminator,direct
0x10011a0 _DrawLightMask aligned-after-terminator,direct
0x1001320 _UpdateLight aligned-after-terminator,direct
0x10015b0 _SetupBoxes aligned-after-terminator,direct
0x1001700 _main aligned-after-terminator,direct
0x1001a00 _Frame aligned-after-terminator,code-pointer
0x10021a0 _GetScreenWidth direct
0x10021b0 _GetScreenHeight aligned-after-terminator,direct
0x10021c0 _ClearBackground aligned-after-terminator,direct
0x10021f0 _BeginDrawing aligned-after-terminator,direct
0x10022f0 _BeginTextureMode aligned-after-terminator,direct
0x10023b0 _EndTextureMode direct
0x1002540 _SetRandomSeed aligned-after-terminator,direct
0x10026e0 _GetRandomValue aligned-after-terminator,direct
0x1002770 _InitWindow aligned-after-terminator,direct
0x10029d0 _EndDrawing restored-direct-tail
0x10029e0 _CloseWindow aligned-after-import-tail,direct
0x1002a00 _rlMatrixMode aligned-after-import-tail,direct
0x1002a30 _rlLoadIdentity aligned-after-terminator,direct
0x1002ab0 _rlMatrixMultiply aligned-after-terminator,direct
0x1002d90 _rlMultMatrixf aligned-after-terminator,direct
0x1002e90 _rlOrtho aligned-after-terminator,direct
0x1003090 _rlViewport aligned-after-terminator,direct
0x10030a0 _rlBegin aligned-after-import-tail,direct
0x10031e0 _rlDrawRenderBatch aligned-after-terminator,direct
0x1004130 _rlEnd direct
0x1004150 _rlVertex3f aligned-after-terminator,direct
0x1004490 _rlVertex2f aligned-after-terminator,direct
0x10044c0 _rlTexCoord2f aligned-after-terminator,direct
0x10044e0 _rlNormal3f aligned-after-terminator,direct
0x10045a0 _rlColor4ub aligned-after-terminator,direct
0x10045d0 _rlSetTexture aligned-after-terminator,direct
0x1004730 _rlEnableFramebuffer aligned-after-terminator,direct
0x1004750 _rlDisableFramebuffer aligned-after-terminator,direct
0x1004770 _rlClearColor aligned-after-terminator,direct
0x10047e0 _rlClearScreenBuffers restored-direct-tail
0x10047f0 _rlSetBlendMode aligned-after-terminator,direct
0x10048f0 _rlSetBlendFactors aligned-after-terminator,direct
0x1004930 _rlglInit aligned-after-terminator,direct
0x1004fa0 _rlLoadTexture aligned-after-terminator,direct
0x10056d0 _rlLoadRenderBatch aligned-after-terminator,direct
0x1005b80 _rlglClose aligned-after-terminator,direct
0x1005c40 _rlUnloadRenderBatch aligned-after-terminator,direct
0x1005d90 _rlSetFramebufferWidth aligned-after-terminator,direct
0x1005da0 _rlSetFramebufferHeight aligned-after-terminator,direct
0x1005db0 _rlGetShaderIdDefault aligned-after-terminator,direct
0x1005dc0 _rlGetShaderLocsDefault aligned-after-terminator,direct
0x1005dd0 _rlDrawRenderBatchActive aligned-after-terminator,direct
0x1005de0 _rlLoadTextureDepth aligned-after-terminator,direct
0x1005f30 _rlUnloadTexture aligned-after-terminator,direct
0x1005f50 _rlLoadFramebuffer aligned-after-terminator,direct
0x1005f80 _rlUnloadFramebuffer aligned-after-terminator,direct
0x1006040 _rlFramebufferAttach aligned-after-terminator,direct
0x1006140 _rlFramebufferComplete aligned-after-terminator,direct
0x1006180 _rlCompileShader aligned-after-terminator,direct
0x1006230 _rlLoadShaderProgram aligned-after-terminator,direct
0x1006350 _ArenaAlloc aligned-after-terminator,direct
0x1006380 _ArenaZero aligned-after-terminator,direct
0x10063d0 _ArenaFree aligned-after-terminator,direct
0x10063f0 _memcpy aligned-after-terminator,direct
0x1006420 _abs aligned-after-terminator,direct
0x1006430 _fabsf aligned-after-terminator,direct
0x1006440 _sinf aligned-after-terminator,direct
0x1006540 _cosf aligned-after-terminator,direct
0x1006640 _ceilf aligned-after-terminator,direct
0x10066a0 _powf aligned-after-terminator,direct
0x10066c0 _acosf aligned-after-terminator,direct
0x1006750 _SetShapesTexture aligned-after-terminator,direct
0x1006820 _DrawCircle aligned-after-terminator,direct
0x1006880 _DrawCircleSector aligned-after-terminator,direct
0x1006ed0 _DrawCircleGradient aligned-after-terminator,direct
0x10070c0 _DrawRectanglePro aligned-after-terminator,direct
0x10073c0 _DrawRectangleRec aligned-after-terminator,direct
0x1007410 _DrawRectangleLinesEx aligned-after-terminator,direct
0x10075b0 _DrawTriangleFan aligned-after-terminator,direct
0x1007780 _CheckCollisionPointRec aligned-after-terminator,direct
0x10077d0 _CheckCollisionRecs aligned-after-terminator,direct
0x1007820 _LoadFontDefault aligned-after-terminator,direct
0x1007b60 _UnloadFontDefault aligned-after-terminator,direct
0x1007c10 _GetFontDefault aligned-after-terminator,direct
0x1007c30 _DrawText aligned-after-terminator,direct
0x1007cd0 _DrawTextEx aligned-after-terminator,direct
0x10080b0 _GetCodepointNext aligned-after-terminator,direct
0x10081e0 _UnloadImage aligned-after-terminator,direct
0x10081f0 _GenImageChecked aligned-after-terminator,direct
0x10082d0 _ImageFromImage aligned-after-terminator,direct
0x10084a0 _LoadTextureFromImage aligned-after-terminator,direct
0x1008510 _LoadRenderTexture aligned-after-terminator,direct
0x1008620 _UnloadTexture aligned-after-terminator,direct
0x1008640 _UnloadRenderTexture aligned-after-terminator,direct
0x1008670 _DrawTextureRec aligned-after-terminator,direct
0x1008760 _DrawTexturePro aligned-after-terminator,direct
0x1008b30 _ColorAlpha aligned-after-terminator,direct
/home/maqa/Driver - San Francisco/.bench/lights2/predictions.json: OK
```

### Build 2 — translation and compilation

Source PE unchanged. Both builds cover all 9295 instructions including all nine original UD2 guards. The generator script rejects any other explicit trap. The PE imports 62 GL functions, window operations, benchmark hooks and ExitProcess. Native GL pointer arguments are rebased except GL buffer offsets. Shader source arrays are unpacked with a checked count. The native compiler's signed and unsigned division helpers are supplied locally. The guest stack callback and return validation are shared with Build 1. Wasm uses a WebGL2 platform with GL submission from the guest. The direct reference compiles the same raylib, example and freestanding math sources to Wasm.

Fast mode's existing image-wide safety check disables relaxed FP for this PE. FABS, FCMOVB, FCMOVNBE, FIADD, FIDIV, FIDIVR, FIMUL and FIST are outside its allowlist. No change to that check. Both modes still fuse 62 entries. The 16 direct leaf call sites reported below avoid the invoke counter. Compilation alone says nothing about output or speed.

```sh
setsid --fork --wait prlimit --as=6442450944 bash measure/lights2/generate.sh
setsid --fork --wait prlimit --as=6442450944 bash measure/lights2/native.sh
setsid --fork --wait prlimit --as=6442450944 bash measure/lights2/web.sh
sha256sum .bench/lights2/{blind/lights,strict,fast}.exe
```

```text
liveness rounds 4 opaque boundaries 1341 direct branches 378 arithmetic writers 977 defined bits 5616 dead defined bits 2411
shard 0 Counter({'guest bytes': 25602, 'instructions': 7339, 'indirect calls': 192, 'explicit traps': 9, 'indirect jumps': 6})
TOTAL {'instructions': 9295, 'guest bytes': 31657, 'indirect calls': 192, 'explicit traps': 9, 'indirect jumps': 7} regions 124 helpers 1982 sources 7
pc	bytes	assembly	reason
010029c7	0f0b	ud2	ud2
0100637a	0f0b	ud2	ud2
010063c4	0f0b	ud2	ud2
010063e8	0f0b	ud2	ud2
01006533	0f0b	ud2	ud2
01006639	0f0b	ud2	ud2
0100669a	0f0b	ud2	ud2
010066bd	0f0b	ud2	ud2
01006746	0f0b	ud2	ud2
fused {'external continuation': 12, 'instructions': 2695, 'calls': 166, 'returns': 63, 'xmm locals': 0, 'external jump': 3, 'opaque': 2, 'direct leaf calls': 16, 'entries': 62}
liveness rounds 4 opaque boundaries 1341 direct branches 378 arithmetic writers 977 defined bits 5616 dead defined bits 2411
shard 0 Counter({'guest bytes': 25602, 'instructions': 7339, 'indirect calls': 192, 'explicit traps': 9, 'indirect jumps': 6})
TOTAL {'instructions': 9295, 'guest bytes': 31657, 'indirect calls': 192, 'explicit traps': 9, 'indirect jumps': 7} regions 124 helpers 1982 sources 7
pc	bytes	assembly	reason
010029c7	0f0b	ud2	ud2
0100637a	0f0b	ud2	ud2
010063c4	0f0b	ud2	ud2
010063e8	0f0b	ud2	ud2
01006533	0f0b	ud2	ud2
01006639	0f0b	ud2	ud2
0100669a	0f0b	ud2	ud2
010066bd	0f0b	ud2	ud2
01006746	0f0b	ud2	ud2
PE mode fast status elision allowed False
fused {'external continuation': 12, 'instructions': 2695, 'calls': 166, 'returns': 63, 'xmm locals': 0, 'external jump': 3, 'predicates': 11, 'opaque': 2, 'direct leaf calls': 16, 'entries': 62}
70 IAT bindings, no code mapped
9f4b4f68b591d146f7691c66ff501d54063621508da22a2de11c28a1f4858fd2  web/strict.wasm
f75199c99a4c70411f87e90971aadc47eea698aa80309287b20a8ffc13ac3290  web/fast.wasm
19dbffd5ae9b33fc85bbcf7b6e5faa23c1e4aac594ce4be97477d1f56d354b5d  web/direct.wasm
47a1cb96cea3ff0b030ad92f0abd94f82b59ba46c4bdb0ab685b58ed7db782bd  .bench/lights2/blind/lights.exe
ec885513ef609431a59bd9dce0705874076b499b02fe66865e492047f39c17c5  .bench/lights2/strict.exe
99f648cba24d2eb242f70617f476654eb006aa572b481941ff10ab5da6f60504  .bench/lights2/fast.exe
```

### Build 2 — strict and fast correctness PASS

The 24 frames include the line overlay on frames 5 and 17. All four captures match the Build 2 original byte for byte, including every light's geometry count and coordinates. The comparison uses RGBA with opaque screenshot alpha as in the reference. All channel errors, fractions over 3 and MAEs were zero. No relaxed guest calls or runtime traps were observed. Per-frame reports are in measure/lights2/checks.csv. The BENCH lines here include capture and file I/O. They are not timing trials.

```sh
python3 -u measure/lights2/check.py native
python3 -u measure/lights2/check.py browser
```

```text
native-strict BENCH 768 17 1 24 28700000 30357970 10000000  exit 0 leftovers 0 ms cpu 119.58333 wall 126.49154
native-strict PATHS 6032608 0 38401
native-strict 24 frames 631296 identical vertices, worst fraction/MAE/peak 0.0 0.0 0.0 sha256 97f12b64e668d07cb3f1179f751328cae86336c81ffbfa76e7cc749f1f9f8dc8
native-fast BENCH 768 17 1 24 28400000 29766278 10000000  exit 0 leftovers 0 ms cpu 118.33333 wall 124.02616
native-fast PATHS 6032608 0 38401
native-fast 24 frames 631296 identical vertices, worst fraction/MAE/peak 0.0 0.0 0.0 sha256 97f12b64e668d07cb3f1179f751328cae86336c81ffbfa76e7cc749f1f9f8dc8
browser-strict GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 6032608 0 38401
browser-strict completed 24 visible, profile removed
browser-strict 24 frames 631296 identical vertices, worst fraction/MAE/peak 0.0 0.0 0.0 sha256 97f12b64e668d07cb3f1179f751328cae86336c81ffbfa76e7cc749f1f9f8dc8
browser-fast GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 6032608 0 38401
browser-fast completed 24 visible, profile removed
browser-fast 24 frames 631296 identical vertices, worst fraction/MAE/peak 0.0 0.0 0.0 sha256 97f12b64e668d07cb3f1179f751328cae86336c81ffbfa76e7cc749f1f9f8dc8
```

### Build 2 — untuned timing procedure

The three requested trials use the same original and native fast EXEs and the same direct and fast Wasm artifacts as built above. Each has 12 warmup and 120 measured frames, the same seed, input sequence, 768 boxes and 17 lights. The timing harness adds two wall-clock timestamps to the window DLL outside the Wine timed loop. They bracket QPC and CPU measurement for correlation with window samples. The hashes below include this DLL. Executable guest code, translator, flags, workload, synchronous browser readback and the gates are unchanged.

The external watcher samples X11 focus, mapped state, bounds and the stacking order of overlapping viewable windows about every 10 ms. It also listens for visibility and focus loss events. The harness rejects gaps over 100 ms. Chrome additionally records focus, document visibility, a canvas hit test at animation callbacks and IntersectionObserver visibility and coverage changes. A hidden, unfocused or obscured window invalidates the attempt. The runner retains logs, stops on invalidity and on resumption preserves completed valid measurements. These are window-system and browser observations. The monitor cannot see every compositor-only Wayland overlay or guarantee no brief obstruction between samples. No desktop pixels were captured for monitoring.

The unchanged ratio uses mean fast Wasm active time divided by original QPC time per frame. Active time includes verification. P95 uses the 114th sorted interval to the next animation callback. Native translation / original and translated / direct Wasm use corresponding elapsed measurements. Timing inside the translated Wasm GL adapters measures wall time to marshal and issue the GL calls. GPU work can overlap or block later on readback. The guest column is tick minus those GL adapters, so it includes dispatch, non-GL runtime and platform overhead, including the platform error check. Verification covers the post-tick default framebuffer check and synchronous readback. These are elapsed components, not GPU timestamp measurements. No outliers were removed.

```sh
setsid --fork --wait prlimit --as=6442450944 bash measure/lights2/monitor.sh
set -o pipefail
python3 -u measure/lights2/trials.py 2>&1 | tee -a .bench/lights2/trials.log
python3 measure/lights2/report.py
```

```text
99f648cba24d2eb242f70617f476654eb006aa572b481941ff10ab5da6f60504  .bench/lights2/timed/fast.exe
47a1cb96cea3ff0b030ad92f0abd94f82b59ba46c4bdb0ab685b58ed7db782bd  .bench/lights2/timed/original.exe
dc02f633888daf2d7a4c3c67e0810bf1e3f7b2e1bd8be4a1f245cfc24730efd8  .bench/lights2/timed/window.dll
f75199c99a4c70411f87e90971aadc47eea698aa80309287b20a8ffc13ac3290  .bench/lights2/web/fast.wasm
19dbffd5ae9b33fc85bbcf7b6e5faa23c1e4aac594ce4be97477d1f56d354b5d  .bench/lights2/web/direct.wasm
trial1-win-original-1 BENCH 768 17 0 120 4500000 6088882 10000000  exit 0 leftovers 0 ms cpu 3.75000 wall 5.07407
trial1-win-original-1 X11 58 samples, focus lost 0 invisible 0 covered 0 max gap ms 10.840 window 1798440191711.466 1798440192320.4646
trial1-win-original-1 VALID
trial1-win-fast-1 BENCH 768 17 0 120 136100000 137097274 10000000  exit 0 leftovers 0 ms cpu 113.41667 wall 114.24773
trial1-win-fast-1 PATHS 32146968 0 205497
trial1-win-fast-1 X11 1323 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.731 window 1798440198692.4507 1798440212402.4204
trial1-win-fast-1 VALID
trial1-web-direct-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6)
trial1-web-direct-1 completed 132 visible, profile removed
trial1-web-direct-1 DOM 133 callbacks, events [[1798440217068.4448, 'focus', True, 'visible'], [1798440217068.5298, 'focus', True, 'visible']] canvas intersections [[1798440217162.72, 1, True]]
trial1-web-direct-1 X11 192 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.262 window 1798440217338.1199 1798440219341.21
trial1-web-direct-1 {"active": 12.567916666663951, "p95": 18.679999999934807, "peak": 23.419999999925494, "tick": 3.1665416666675203, "verify": 9.401374999996431, "paths": null}
trial1-web-direct-1 VALID
trial1-web-fast-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 32146968 0 205497
trial1-web-fast-1 completed 132 visible, profile removed
trial1-web-fast-1 DOM 133 callbacks, events [[1798440220511.15, 'focus', True, 'visible'], [1798440220511.195, 'focus', True, 'visible']] canvas intersections [[1798440220527.935, 1, True]]
trial1-web-fast-1 X11 1277 samples, focus lost 0 invisible 0 covered 0 max gap ms 12.813 window 1798440222034.2551 1798440235373.105
trial1-web-fast-1 {"active": 110.65816666668204, "p95": 121.69499999983236, "peak": 179.93500000005588, "tick": 99.6776666666905, "verify": 10.980499999991537, "paths": [32146968, 0, 205497], "gl": 1.4717083335272036, "guest": 98.2059583331633}
trial1-web-fast-1 VALID
trial 1 native/orig 22.51600 web/orig 21.80857 web/direct 8.80481 p95 121.69500 FAIL
trial2-win-original-1 BENCH 768 17 0 120 4100000 5829483 10000000  exit 0 leftovers 0 ms cpu 3.41667 wall 4.85790
trial2-win-original-1 X11 56 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.069 window 1798440236963.3662 1798440237546.365
trial2-win-original-1 VALID
trial2-win-fast-1 BENCH 768 17 0 120 138200000 139077167 10000000  exit 0 leftovers 0 ms cpu 115.16667 wall 115.89764
trial2-win-fast-1 PATHS 32146968 0 205497
trial2-win-fast-1 X11 1342 samples, focus lost 0 invisible 0 covered 0 max gap ms 12.585 window 1798440243947.3508 1798440257855.32
trial2-win-fast-1 VALID
trial2-web-direct-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6)
trial2-web-direct-1 completed 132 visible, profile removed
trial2-web-direct-1 DOM 133 callbacks, events [[1798440262533.0999, 'focus', True, 'visible'], [1798440262533.135, 'focus', True, 'visible']] canvas intersections [[1798440262622.345, 1, True]]
trial2-web-direct-1 X11 192 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.342 window 1798440262791.0598 1798440264793.67
trial2-web-direct-1 {"active": 12.670791666671478, "p95": 17.760000000009313, "peak": 23.705000000074506, "tick": 3.05845833333636, "verify": 9.612333333335119, "paths": null}
trial2-web-direct-1 VALID
trial2-web-fast-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 32146968 0 205497
trial2-web-fast-1 completed 132 visible, profile removed
trial2-web-fast-1 DOM 133 callbacks, events [[1798440265992.02, 'focus', True, 'visible'], [1798440265992.08, 'focus', True, 'visible']] canvas intersections [[1798440266249.8699, 1, True]]
trial2-web-fast-1 X11 1284 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.426 window 1798440267506.175 1798440280951.215
trial2-web-fast-1 {"active": 111.5512499999934, "p95": 123.55500000016764, "peak": 133.21500000008382, "tick": 100.83808333333776, "verify": 10.713166666655638, "paths": [32146968, 0, 205497], "gl": 1.4145416667510289, "guest": 99.42354166658673}
trial2-web-fast-1 VALID
trial 2 native/orig 23.85755 web/orig 22.96284 web/direct 8.80381 p95 123.55500 FAIL
trial3-win-original-1 BENCH 768 17 0 120 4200000 5219066 10000000  exit 0 leftovers 0 ms cpu 3.50000 wall 4.34922
trial3-win-original-1 X11 50 samples, focus lost 0 invisible 0 covered 0 max gap ms 10.716 window 1798440282586.2654 1798440283109.2644
trial3-win-original-1 VALID
trial3-win-fast-1 BENCH 768 17 0 120 133100000 133970044 10000000  exit 0 leftovers 0 ms cpu 110.91667 wall 111.64170
trial3-win-fast-1 PATHS 32146968 0 205497
trial3-win-fast-1 X11 1292 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.181 window 1798440289428.2505 1798440302825.2185
trial3-win-fast-1 VALID
trial3-web-direct-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6)
trial3-web-direct-1 completed 132 visible, profile removed
trial3-web-direct-1 DOM 133 callbacks, events [[1798440307483.485, 'focus', True, 'visible'], [1798440307483.5151, 'focus', True, 'visible']] canvas intersections [[1798440307497.4202, 1, True]]
trial3-web-direct-1 X11 191 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.445 window 1798440307762.71 1798440309761.83
trial3-web-direct-1 {"active": 12.46212500000062, "p95": 18.455000000074506, "peak": 22.604999999981374, "tick": 3.1098333333289094, "verify": 9.35229166667171, "paths": null}
trial3-web-direct-1 VALID
trial3-web-fast-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 32146968 0 205497
trial3-web-fast-1 completed 132 visible, profile removed
trial3-web-fast-1 DOM 133 callbacks, events [[1798440310929.05, 'focus', True, 'visible'], [1798440310929.0952, 'focus', True, 'visible']] canvas intersections [[1798440311196.1902, 1, True]]
trial3-web-fast-1 X11 1282 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.530 window 1798440312493.125 1798440325877.79
trial3-web-fast-1 {"active": 111.0571666666714, "p95": 121.73999999999069, "peak": 133.74500000011176, "tick": 100.32550000001017, "verify": 10.73166666666124, "paths": [32146968, 0, 205497], "gl": 1.3749166667170356, "guest": 98.95058333329312}
trial3-web-fast-1 VALID
trial 3 native/orig 25.66935 web/orig 25.53495 web/direct 8.91158 p95 121.74000 FAIL
trial original_ms native_ms direct_ms fast_ms native/orig fast/orig fast/direct GL_ms guest_ms verify_ms p95_ms max_ms
1 5.07407 114.24773 12.56792 110.65817 22.51600 21.80857 8.80481 1.47171 98.20596 10.98050 121.69500 179.93500
  p95/active ratio checks False False strict dispatcher share 100.00000%
2 4.85790 115.89764 12.67079 111.55125 23.85755 22.96284 8.80381 1.41454 99.42354 10.71317 123.55500 133.21500
  p95/active ratio checks False False strict dispatcher share 100.00000%
3 4.34922 111.64170 12.46213 111.05717 25.66935 25.53495 8.91158 1.37492 98.95058 10.73167 121.74000 133.74500
  p95/active ratio checks False False strict dispatcher share 100.00000%
invalid attempts 0
```

### Build 2 gate — FAIL in all three trials, stopped

Both unchanged gates failed each time. Fast Wasm took 21.80857×, 22.96284× and 25.53495× the original against the limit of 5×. Its browser p95 intervals were 121.695, 123.555 and 121.740 ms against 33.3 ms. All 12 target runs were valid on their first attempt. The 720 browser samples are in [timings.csv](measure/lights2/timings.csv) and the per-run coverage checks are in [visibility.csv](measure/lights2/visibility.csv). Each raw X11 trace remains under .bench/lights2. No frame exceeded one second.

In every trial the timed workload plus warmup produced 32,146,968 dispatched guest calls, 0 relaxed entries and 205,497 host transitions in both native and Wasm. This is 100% non-relaxed among counted invocations, including ineligible functions. The image safety guard prevented relaxed FP generation. This does not measure the speedup that relaxing it might give. Tick time outside the timed GL adapters alone averaged 98.206–99.424 ms per frame. Even removing both GL adapter time and post-tick verification would leave that component above the frame budget. No performance tuning or gate changes.

### Build 2 repair — original fast mode rejection

The first rejection was FIADD at 0x01001f6d in Frame. fast.safe_image iterates the entire PE .text section in address order. A mnemonic beginning with F outside fast.allowed immediately returns false. In fuse.py that single false result guarded every call to fast.versions, even for unrelated balanced leaves. Integer predicates and ordinary fusion remained active. 79 instructions would individually reject the image. Names below are for after-the-fact reporting only. The minimal test appends a sibling containing FIADD to a balanced load/store leaf. The leaf alone passes and the concatenation fails.

```sh
driver-wasm-port/.venv/bin/python measure/lights2/reject.py
```
```text
isolated leaf d9442404d91c24c3 True with FIADD sibling db0424da0424db1c24c3 False
01001f6d _Frame da44244c fiadd dword ptr [esp+4Ch] F outside allowed
01001f9d _Frame da442448 fiadd dword ptr [esp+48h] F outside allowed
01001fcd _Frame da442444 fiadd dword ptr [esp+44h] F outside allowed
01001ffc _Frame da442440 fiadd dword ptr [esp+40h] F outside allowed
01004795 _rlClearColor de7c2416 fidivr word ptr [esp+16h] F outside allowed
010047a0 _rlClearColor de7c2414 fidivr word ptr [esp+14h] F outside allowed
010047ab _rlClearColor de7c2412 fidivr word ptr [esp+12h] F outside allowed
010047b6 _rlClearColor de7c2410 fidivr word ptr [esp+10h] F outside allowed
01005164 _rlLoadTexture da4c2448 fimul dword ptr [esp+48h] F outside allowed
0100516c _rlLoadTexture da4c244c fimul dword ptr [esp+4Ch] F outside allowed
010051fd _rlLoadTexture da8c24a0000000 fimul dword ptr [esp+0A0h] F outside allowed
01005251 _rlLoadTexture da4c2470 fimul dword ptr [esp+70h] F outside allowed
010052a1 _rlLoadTexture da8c2488000000 fimul dword ptr [esp+88h] F outside allowed
010052f5 _rlLoadTexture da4c2464 fimul dword ptr [esp+64h] F outside allowed
01005334 _rlLoadTexture da4c2458 fimul dword ptr [esp+58h] F outside allowed
01005389 _rlLoadTexture da8c24ac000000 fimul dword ptr [esp+0ACh] F outside allowed
010053d0 _rlLoadTexture da4c247c fimul dword ptr [esp+7Ch] F outside allowed
0100542a _rlLoadTexture da8c2494000000 fimul dword ptr [esp+94h] F outside allowed
01006434 _fabsf d9e1 fabs F outside allowed
01006479 _sinf dbd1 fcmovnbe st,st(1) F outside allowed
0100648f _sinf dbd2 fcmovnbe st,st(2) F outside allowed
010064a5 _sinf dbd1 fcmovnbe st,st(1) F outside allowed
010064b3 _sinf dbd1 fcmovnbe st,st(1) F outside allowed
0100657f _cosf dbd1 fcmovnbe st,st(1) F outside allowed
01006595 _cosf dbd2 fcmovnbe st,st(2) F outside allowed
010065ab _cosf dbd1 fcmovnbe st,st(1) F outside allowed
010065b9 _cosf dbd1 fcmovnbe st,st(1) F outside allowed
01006649 _ceilf d9e1 fabs F outside allowed
0100666c _ceilf db542404 fist dword ptr [esp+4] F outside allowed
010066c9 _acosf d9e1 fabs F outside allowed
010066fe _acosf da4c2408 fimul dword ptr [esp+8] F outside allowed
0100670f _acosf da742404 fidiv dword ptr [esp+4] F outside allowed
01006734 _acosf dbd1 fcmovnbe st,st(1) F outside allowed
010068c6 _DrawCircleSector dac1 fcmovb st,st(1) F outside allowed
010068d2 _DrawCircleSector dbd2 fcmovnbe st,st(2) F outside allowed
010068d6 _DrawCircleSector dbd1 fcmovnbe st,st(1) F outside allowed
010069b1 _DrawCircleSector dab424a0000000 fidiv dword ptr [esp+0A0h] F outside allowed
01006a9e _DrawCircleSector dab42484000000 fidiv dword ptr [esp+84h] F outside allowed
01006ab5 _DrawCircleSector dab42480000000 fidiv dword ptr [esp+80h] F outside allowed
01006aee _DrawCircleSector dab4248c000000 fidiv dword ptr [esp+8Ch] F outside allowed
01006b05 _DrawCircleSector dab42488000000 fidiv dword ptr [esp+88h] F outside allowed
01006b88 _DrawCircleSector dab42494000000 fidiv dword ptr [esp+94h] F outside allowed
01006b9f _DrawCircleSector dab42490000000 fidiv dword ptr [esp+90h] F outside allowed
01006c18 _DrawCircleSector dab4249c000000 fidiv dword ptr [esp+9Ch] F outside allowed
01006c2f _DrawCircleSector dab42498000000 fidiv dword ptr [esp+98h] F outside allowed
01006d11 _DrawCircleSector da742464 fidiv dword ptr [esp+64h] F outside allowed
01006d22 _DrawCircleSector da742460 fidiv dword ptr [esp+60h] F outside allowed
01006d5f _DrawCircleSector da74246c fidiv dword ptr [esp+6Ch] F outside allowed
01006d7a _DrawCircleSector da742468 fidiv dword ptr [esp+68h] F outside allowed
01006df3 _DrawCircleSector da742474 fidiv dword ptr [esp+74h] F outside allowed
01006e04 _DrawCircleSector da742470 fidiv dword ptr [esp+70h] F outside allowed
01006e71 _DrawCircleSector da74247c fidiv dword ptr [esp+7Ch] F outside allowed
01006e82 _DrawCircleSector da742478 fidiv dword ptr [esp+78h] F outside allowed
01006fee _DrawCircleGradient da4c244c fimul dword ptr [esp+4Ch] F outside allowed
0100705a _DrawCircleGradient da4c2450 fimul dword ptr [esp+50h] F outside allowed
010072a0 _DrawRectanglePro da742444 fidiv dword ptr [esp+44h] F outside allowed
010072b1 _DrawRectanglePro da742440 fidiv dword ptr [esp+40h] F outside allowed
010072e4 _DrawRectanglePro da74244c fidiv dword ptr [esp+4Ch] F outside allowed
010072f5 _DrawRectanglePro da742448 fidiv dword ptr [esp+48h] F outside allowed
01007328 _DrawRectanglePro da742454 fidiv dword ptr [esp+54h] F outside allowed
01007339 _DrawRectanglePro da742450 fidiv dword ptr [esp+50h] F outside allowed
0100736c _DrawRectanglePro da74245c fidiv dword ptr [esp+5Ch] F outside allowed
0100737d _DrawRectanglePro da742458 fidiv dword ptr [esp+58h] F outside allowed
0100764d _DrawTriangleFan da742420 fidiv dword ptr [esp+20h] F outside allowed
0100765e _DrawTriangleFan da742424 fidiv dword ptr [esp+24h] F outside allowed
01007690 _DrawTriangleFan da74242c fidiv dword ptr [esp+2Ch] F outside allowed
010076a1 _DrawTriangleFan da742428 fidiv dword ptr [esp+28h] F outside allowed
010076d6 _DrawTriangleFan da742434 fidiv dword ptr [esp+34h] F outside allowed
010076e7 _DrawTriangleFan da742430 fidiv dword ptr [esp+30h] F outside allowed
0100771b _DrawTriangleFan da74243c fidiv dword ptr [esp+3Ch] F outside allowed
0100772c _DrawTriangleFan da742438 fidiv dword ptr [esp+38h] F outside allowed
01007d6e _DrawTextEx dab42494000000 fidiv dword ptr [esp+94h] F outside allowed
01007df8 _DrawTextEx dab42484000000 fidiv dword ptr [esp+84h] F outside allowed
01007e17 _DrawTextEx da8c2490000000 fimul dword ptr [esp+90h] F outside allowed
01007e43 _DrawTextEx da8c248c000000 fimul dword ptr [esp+8Ch] F outside allowed
01007f22 _DrawTextEx da8c2480000000 fimul dword ptr [esp+80h] F outside allowed
01008803 _DrawTexturePro dbd1 fcmovnbe st,st(1) F outside allowed
01008813 _DrawTexturePro dbd2 fcmovnbe st,st(2) F outside allowed
0100881f _DrawTexturePro dbd3 fcmovnbe st,st(3) F outside allowed
rejecting instructions 79 {'FIADD': 4, 'FIDIVR': 4, 'FIMUL': 16, 'FABS': 3, 'FCMOVNBE': 14, 'FIST': 1, 'FIDIV': 36, 'FCMOVB': 1}
```

### Build 2 repair — per-function eligibility and dynamic counts

A recognized strict-only producer in a sibling no longer disqualifies a balanced leaf. Classify each body separately, require a consistent depth on all incoming edges and an empty x87 stack on return. Control-word writers, unsupported local operations and calls stay strict here. Entry checks the actual thread's empty tag mask, TOP and CW (007F or 027F). A possible status reader, state save or unknown observer anywhere retains a conservative veto because flags can escape across returns. No observer was found in this PE. This remains relaxed arithmetic with the existing range and rounding limitations, not a new strict implementation.

Diagnostics count each executed x87 instruction, including loads, stores, comparisons and control instructions, in the selected body or page, with no double-counting of unused alternatives. Per-PC counters are compiled out of speed artifacts. Counts include setup, warmup, 120 frames and teardown through BenchFinish. The independent 24-frame capture includes overlays. Original and strict artifacts were unchanged.

```sh
BUILD=lights2-regions PE_COUNT=1 setsid --fork --wait prlimit --as=6442450944 bash measure/lights2/variant.sh
driver-wasm-port/.venv/bin/python measure/lights2/regions_test.py
driver-wasm-port/.venv/bin/python measure/pe/fast_test.py
BUILD=lights2-regions PYTHONPATH=measure/lights2 python3 -u -c "from check import check,b; check('fast','browser'); b.browser('fast','counts',False,120)"
driver-wasm-port/.venv/bin/python measure/lights2/count.py lights2-regions
```

```text
PE mode fast status elision allowed True
fused {'external continuation': 12, 'instructions': 2695, 'calls': 166, 'returns': 63, 'relaxed leaves': 7, 'max depth': 7, 'xmm locals': 0, 'external jump': 3, 'predicates': 11, 'opaque': 2, 'direct leaf calls': 16, 'entries': 62}
70 IAT bindings, no code mapped
2dfd4cdea752268d9b824719c9d0df677369f1db282cdb31e466ec02adc51e99  web/fast.wasm
mixed bodies, control changes, status escapes and 7 guarded leaf pairs passed
observer, stack shape, control change, call and generated guard checks passed
browser-fast GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 6032608 2247203 38401
browser-fast completed 24 visible, profile removed
browser-fast 24 frames 631296 identical vertices, worst fraction/MAE/peak 0.0 0.0 0.0 sha256 97f12b64e668d07cb3f1179f751328cae86336c81ffbfa76e7cc749f1f9f8dc8
counts GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 32146968 12044838 205497
counts completed 132 visible, profile removed
browser-fast {'static': 6032583, 'strict': 76874327, 'relaxed': 29936173, 'to fused': 4528742, 'entry or callback': 25} fast x87 28.027369%
target counts [('_rlVertex3f', 1380572), ('_rlVertex2f', 1380572), ('_rlTexCoord2f', 1336508), ('_rlSetTexture', 336100), ('_CheckCollisionRecs', 314880), ('_CheckCollisionPointRec', 313344), ('_rlColor4ub', 219050), ('_rlBegin', 168458), ('_rlEnd', 168050), ('_DrawTriangleFan', 159141), ('_ComputeShadowVolumeForEdge', 105511), ('_sinf', 51408), ('_cosf', 51408), ('_rlNormal3f', 8501), ('_DrawRectanglePro', 6581)]
top x87 [(('_rlVertex3f', 'strict'), 27611440), (('_DrawTriangleFan', 'strict'), 16550664), (('_UpdateLight', 'strict'), 13335300), (('_ComputeShadowVolumeForEdge', 'relaxed'), 12239276), (('_rlVertex2f', 'strict'), 8283432), (('_CheckCollisionRecs', 'relaxed'), 6297600), (('_rlTexCoord2f', 'relaxed'), 5346032), (('_CheckCollisionPointRec', 'relaxed'), 5326848), (('_cosf', 'strict'), 4009824), (('_sinf', 'strict'), 3958416), (('_DrawCircleSector', 'strict'), 761736), (('_DrawCircleGradient', 'strict'), 590784), (('_rlMatrixMultiply', 'strict'), 533120), (('_DrawRectanglePro', 'strict'), 533061), (('_rlEnd', 'relaxed'), 505374)]
counts {'static': 32146835, 'strict': 411817494, 'relaxed': 162320381, 'to fused': 24139363, 'entry or callback': 133} fast x87 28.272021%
target counts [('_rlVertex3f', 7370576), ('_rlVertex2f', 7370576), ('_rlTexCoord2f', 7128224), ('_rlSetTexture', 1756712), ('_CheckCollisionPointRec', 1723392), ('_CheckCollisionRecs', 1723392), ('_rlColor4ub', 1158856), ('_rlBegin', 880600), ('_rlEnd', 878356), ('_DrawTriangleFan', 865552), ('_ComputeShadowVolumeForEdge', 578669), ('_sinf', 282744), ('_cosf', 282744), ('_rlDrawRenderBatch', 18882), ('_rlMatrixMultiply', 12066)]
top x87 [(('_rlVertex3f', 'strict'), 147411520), (('_DrawTriangleFan', 'strict'), 90017408), (('_UpdateLight', 'strict'), 73281724), (('_ComputeShadowVolumeForEdge', 'relaxed'), 67125604), (('_rlVertex2f', 'strict'), 44223456), (('_CheckCollisionRecs', 'relaxed'), 34467840), (('_CheckCollisionPointRec', 'relaxed'), 29297664), (('_rlTexCoord2f', 'relaxed'), 28512896), (('_cosf', 'strict'), 22054032), (('_sinf', 'strict'), 21771288), (('_DrawCircleSector', 'strict'), 4189548), (('_DrawCircleGradient', 'strict'), 3249312), (('_rlMatrixMultiply', 'strict'), 2871708), (('_rlEnd', 'relaxed'), 2641800), (('_DrawTexturePro', 'strict'), 1277760)]
```

### Build 2 repair — profile before the first performance round

Of the 32,146,968 invocations through the guest dispatcher, 32,146,835 executed immediate CALLs. 24,139,363 went to already fused entries. The remaining 133 are initial entry and frame callbacks. The static count is an upper bound on replaceable invocations. It excludes direct leaves that already bypass invoke, GL imports and intra-function routing. The totals and per-target counts above come from executed PCs, with targets looked up from instruction bytes.

The CPU profile uses an instrumented -O2 DWARF build (Emscripten reported limited Binaryen post-link optimization for DWARF). Chrome provided real post-initialization RAM, the current thread and callback. Node's V8 replayed that same module and sequence with graphics output suppressed. Its JS adapter allows only the output commands seen below, deterministic input, clock and a successful GL error check. No absent return data was guessed for shader, buffer or texture initialization. The host checker must reset between warmup and frame 0. The first diagnostic replay exposed this with an abort. The corrected replay re-instantiates host globals, copying back the warmed guest RAM and thread. This is CPU attribution only. All gate runs use real Chrome rendering.

120 timed callbacks in V8 TurboFan with SIGRT samples every 73391 ns. Per-sample JIT function and nearest recorded source position are matched against DWARF. Wall ms per category use sample fractions of the profiled interval. Mixed lines are charged once. These are statistical estimates, especially within inlined code. 33,859 samples have an exact JIT position. 95.5% are assigned, including 0.096% other router work. The largest two exclusive functions are quotient87 and fx_real_store. First priorities are integer-operand division, float transfers, keeping the stack in locals and eliminating repeated router transitions. No part of this replay is used as a gate trial.

```sh
BUILD=lights2-prof PE_SAMPLE=1 setsid --fork --wait prlimit --as=6442450944 bash measure/lights2/variant.sh
BUILD=lights2-prof PYTHONPATH=measure/lights2 python3 -u -c "from check import b; b.browser('fast','snapshot',False,120,snapshot=True)"
bash measure/lights2/sample.sh
python3 measure/lights2/attribute.py
```

```text
frames 120 elapsed ms 10732.798574999999 mean 89.43998812499999 warmup [ 2923448, 1095500, 18576 ] all [ 29216473, 10949337, 185824 ]
imports {
  config: 396,
  emscripten_get_now: 407744,
  glUseProgram: 23500,
  glBindFramebuffer: 4752,
  glViewport: 4752,
  glClearColor: 2508,
  glClear: 2508,
  glBlendFunc: 9240,
  glBlendEquation: 9240,
  glBindBuffer: 52294,
  glBufferSubData: 19016,
  glUniformMatrix4fv: 4754,
  glVertexAttribPointer: 19016,
  glEnableVertexAttribArray: 19016,
  glUniform4f: 4754,
  glUniform1i: 4754,
  glActiveTexture: 4754,
  glBindTexture: 11884,
  glDrawArrays: 2244,
  glDrawElements: 4886,
  glGetError: 132
}
samples 146037 JIT source position exact 33859 mapped 139498
x87-arithmetic 48819 33.429% 29.8991 ms/frame
x87-conversion 22884 15.670% 14.0152 ms/frame
dispatch 17911 12.265% 10.9695 ms/frame
x87-stack 12986 8.892% 7.9532 ms/frame
guest-memory 11121 7.615% 6.8110 ms/frame
registers 7928 5.429% 4.8555 ms/frame
unknown 6571 4.500% 4.0244 ms/frame
x87-flags 5309 3.635% 3.2515 ms/frame
calls 5238 3.587% 3.2080 ms/frame
router-helper-setup 3701 2.534% 2.2667 ms/frame
integer-flags 1938 1.327% 1.1869 ms/frame
relaxed-fp 1491 1.021% 0.9132 ms/frame
router-other 140 0.096% 0.0857 ms/frame
functions [('quotient87', 29262), ('fx_real_store', 22007), ('page52', 11057), ('page51', 7098), ('page101', 6884), ('', 6539), ('fx_soft', 6355), ('result87', 4831), ('slow52', 3241), ('plus87', 3059), ('op991', 2158), ('invoke', 1834), ('page4', 1801), ('op407', 1582), ('page50', 1506), ('op989', 1486), ('tail', 1375), ('page49', 1134), ('op22', 1126), ('slow49', 1024), ('op162', 914), ('op963', 907)]
```

### Build 2 repair round 1 of 2 — FAIL

Extend the PE fast body limit to 4096 bytes. Lower signed 16/32-bit integer memory arithmetic, including division, at PC53 only. Permit calls at proven local depth zero. Spill registers and flags, propagate unwinds, recheck actual TOP, tags and CW on return, and transfer to the original page continuation if they changed. Bind immediate calls to generated bodies even across units with the same stack push, region redirect and checked return. Both entry points and interior page cases remain available. The relaxed entry counter includes direct calls, so it cannot be divided by the remaining dispatcher count to infer operation share.

Native and browser fast remained exact. Strict artifacts were not changed. Direct binding reduced dispatch from 32,146,968 to 589,709 invocations. 447,124,964 of 574,137,875 executed x87 instructions were relaxed (77.877629%). All three trials missed both unchanged gates. No invalid attempts. The measured release binaries and separate diagnostic builds used the same generated C. The second CPU profile assigned 95.006% of samples. Software float stores, arithmetic and register traffic remained expensive. UpdateLight, sinf and cosf together account for most of the remaining strict x87 instructions. Frame data and visibility records are in measure/lights2/round1.

```sh
export BUILD=lights2-r1
setsid --fork --wait prlimit --as=6442450944 bash measure/lights2/variant.sh
PYTHONPATH=measure/lights2 python3 -u -c "from check import check; check('fast','native'); check('fast','browser')"
python3 -u measure/lights2/trials.py
python3 measure/lights2/report.py
setsid --fork --wait prlimit --as=6442450944 bash measure/lights2/diagnostic.sh counts
BUILD=lights2-r1-counts python3 measure/lights2/diagnostic.py
driver-wasm-port/.venv/bin/python measure/lights2/count.py lights2-r1-counts
setsid --fork --wait prlimit --as=6442450944 bash measure/lights2/diagnostic.sh profile
export BUILD=lights2-r1-profile
python3 measure/lights2/diagnostic.py
bash measure/lights2/sample.sh
python3 measure/lights2/attribute.py
driver-wasm-port/.venv/bin/python measure/lights2/boundary_test.py
```
```text
empty call guard, live slot, unknown call, CW change and signed integer operands passed
55c6861672818ba18790ed78f04494c3646d9cfbc2d8ac1bf27bcd5137d4a87c  .bench/lights2-r1/timed/fast.exe
47a1cb96cea3ff0b030ad92f0abd94f82b59ba46c4bdb0ab685b58ed7db782bd  .bench/lights2-r1/timed/original.exe
dc02f633888daf2d7a4c3c67e0810bf1e3f7b2e1bd8be4a1f245cfc24730efd8  .bench/lights2-r1/timed/window.dll
19dbffd5ae9b33fc85bbcf7b6e5faa23c1e4aac594ce4be97477d1f56d354b5d  .bench/lights2-r1/web/direct.wasm
74815e472ca1992018836bc4455361270b0636364a3f215cdb3487ca3a0b43fb  .bench/lights2-r1/web/fast.wasm
PE mode fast status elision allowed True
fused {'external continuation': 13, 'instructions': 6723, 'calls': 386, 'returns': 75, 'relaxed bodies': 20, 'max depth': 7, 'xmm locals': 0, 'external jump': 4, 'strict fallback': 5, 'predicates': 25, 'opaque': 3, 'entries': 74, 'direct call sites': 220}
70 IAT bindings, no code mapped
native-fast BENCH 768 17 1 24 7800000 9401500 10000000  exit 0 leftovers 0 ms cpu 32.50000 wall 39.17292
native-fast PATHS 107921 5174026 38401
native-fast 24 frames 631296 identical vertices, worst fraction/MAE/peak 0.0 0.0 0.0 sha256 97f12b64e668d07cb3f1179f751328cae86336c81ffbfa76e7cc749f1f9f8dc8
browser-fast GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 107921 5174026 38401
browser-fast completed 24 visible, profile removed
browser-fast 24 frames 631296 identical vertices, worst fraction/MAE/peak 0.0 0.0 0.0 sha256 97f12b64e668d07cb3f1179f751328cae86336c81ffbfa76e7cc749f1f9f8dc8
trial1-win-original-1 BENCH 768 17 0 120 4300000 6038092 10000000  exit 0 leftovers 0 ms cpu 3.58333 wall 5.03174
trial1-win-original-1 X11 58 samples, focus lost 0 invisible 0 covered 0 max gap ms 10.831 window 1798440913892.9656 1798440914496.9646
trial1-win-original-1 VALID
trial1-win-fast-1 BENCH 768 17 0 120 34600000 35063464 10000000  exit 0 leftovers 0 ms cpu 28.83333 wall 29.21955
trial1-win-fast-1 PATHS 589709 27676085 205497
trial1-win-fast-1 X11 338 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.212 window 1798440919773.955 1798440923280.9487
trial1-win-fast-1 VALID
trial1-web-direct-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6)
trial1-web-direct-1 completed 132 visible, profile removed
trial1-web-direct-1 DOM 133 callbacks, events [[1798440927927.8699, 'focus', True, 'visible'], [1798440927927.905, 'focus', True, 'visible']] canvas intersections [[1798440928024.38, 1, True]]
trial1-web-direct-1 X11 192 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.170 window 1798440928213.3298 1798440930216.125
trial1-web-direct-1 {"active": 12.656583333333645, "p95": 17.955000000074506, "peak": 22.12000000011176, "tick": 3.117041666666046, "verify": 9.5395416666676, "paths": null}
trial1-web-direct-1 VALID
trial1-web-fast-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 589709 27676085 205497
trial1-web-fast-1 completed 132 visible, profile removed
trial1-web-fast-1 DOM 133 callbacks, events [[1798440931470.125, 'focus', True, 'visible'], [1798440931470.165, 'focus', True, 'visible']] canvas intersections [[1798440931659.71, 1, True]]
trial1-web-fast-1 X11 417 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.362 window 1798440932083.67 1798440936432.06
trial1-web-fast-1 {"active": 35.833833333322154, "p95": 42.27000000001863, "peak": 70.99000000022352, "tick": 27.79125000000155, "verify": 8.042583333320604, "paths": [589709, 27676085, 205497], "gl": 1.258708333336593, "guest": 26.532541666664958}
trial1-web-fast-1 VALID
trial 1 native/orig 5.80704 web/orig 7.12155 web/direct 2.83124 p95 42.27000 FAIL
trial2-win-original-1 BENCH 768 17 0 120 4100000 5221492 10000000  exit 0 leftovers 0 ms cpu 3.41667 wall 4.35124
trial2-win-original-1 X11 51 samples, focus lost 0 invisible 0 covered 0 max gap ms 10.726 window 1798440937942.922 1798440938465.9214
trial2-win-original-1 VALID
trial2-win-fast-1 BENCH 768 17 0 120 32800000 33295716 10000000  exit 0 leftovers 0 ms cpu 27.33333 wall 27.74643
trial2-win-fast-1 PATHS 589709 27676085 205497
trial2-win-fast-1 X11 319 samples, focus lost 0 invisible 0 covered 0 max gap ms 17.142 window 1798440943802.9116 1798440947132.9055
trial2-win-fast-1 VALID
trial2-web-direct-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6)
trial2-web-direct-1 completed 132 visible, profile removed
trial2-web-direct-1 DOM 133 callbacks, events [[1798440951823.45, 'focus', True, 'visible'], [1798440951823.515, 'focus', True, 'visible']] canvas intersections [[1798440951915.01, 1, True]]
trial2-web-direct-1 X11 193 samples, focus lost 0 invisible 0 covered 0 max gap ms 16.304 window 1798440952115.8398 1798440954150.63
trial2-web-direct-1 {"active": 12.590791666662941, "p95": 19.389999999664724, "peak": 33.45999999996275, "tick": 3.4412500000131936, "verify": 9.149541666649748, "paths": null}
trial2-web-direct-1 VALID
trial2-web-fast-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 589709 27676085 205497
trial2-web-fast-1 completed 132 visible, profile removed
trial2-web-fast-1 DOM 133 callbacks, events [[1798440955343.4502, 'focus', True, 'visible'], [1798440955343.485, 'focus', True, 'visible']] canvas intersections [[1798440955542.705, 1, True]]
trial2-web-fast-1 X11 407 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.177 window 1798440955967.3152 1798440960205.6
trial2-web-fast-1 {"active": 34.90724999998929, "p95": 43.6999999997206, "peak": 57.06000000005588, "tick": 27.597249999972217, "verify": 7.310000000017073, "paths": [589709, 27676085, 205497], "gl": 1.2075416668706263, "guest": 26.38970833310159}
trial2-web-fast-1 VALID
trial 2 native/orig 6.37667 web/orig 8.02236 web/direct 2.77244 p95 43.70000 FAIL
trial3-win-original-1 BENCH 768 17 0 120 4200000 5343416 10000000  exit 0 leftovers 0 ms cpu 3.50000 wall 4.45285
trial3-win-original-1 X11 51 samples, focus lost 0 invisible 0 covered 0 max gap ms 12.064 window 1798440961716.8794 1798440962251.8784
trial3-win-original-1 VALID
trial3-win-fast-1 BENCH 768 17 0 120 33400000 33846445 10000000  exit 0 leftovers 0 ms cpu 27.83333 wall 28.20537
trial3-win-fast-1 PATHS 589709 27676085 205497
trial3-win-fast-1 X11 327 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.345 window 1798440967540.869 1798440970925.8628
trial3-win-fast-1 VALID
trial3-web-direct-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6)
trial3-web-direct-1 completed 132 visible, profile removed
trial3-web-direct-1 DOM 133 callbacks, events [[1798440975598.6401, 'focus', True, 'visible'], [1798440975598.74, 'focus', True, 'visible']] canvas intersections [[1798440975717.5, 1, True]]
trial3-web-direct-1 X11 191 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.218 window 1798440975899.31 1798440977902.245
trial3-web-direct-1 {"active": 12.502166666660923, "p95": 18.87000000011176, "peak": 22.165000000037253, "tick": 2.9777916666779976, "verify": 9.524374999982925, "paths": null}
trial3-web-direct-1 VALID
trial3-web-fast-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 589709 27676085 205497
trial3-web-fast-1 completed 132 visible, profile removed
trial3-web-fast-1 DOM 133 callbacks, events [[1798440979083.7, 'focus', True, 'visible'], [1798440979083.735, 'focus', True, 'visible']] canvas intersections [[1798440979280.5352, 1, True]]
trial3-web-fast-1 X11 395 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.493 window 1798440979685.08 1798440983807.26
trial3-web-fast-1 {"active": 33.91658333331579, "p95": 38.71499999985099, "peak": 43.010000000242144, "tick": 26.907208333323556, "verify": 7.009374999992236, "paths": [589709, 27676085, 205497], "gl": 1.1475416665469917, "guest": 25.759666666776564}
trial3-web-fast-1 VALID
trial 3 native/orig 6.33423 web/orig 7.61683 web/direct 2.71286 p95 38.71500 FAIL
trial original_ms native_ms direct_ms fast_ms native/orig fast/orig fast/direct GL_ms guest_ms verify_ms p95_ms max_ms
1 5.03174 29.21955 12.65658 35.83383 5.80704 7.12155 2.83124 1.25871 26.53254 8.04258 42.27000 70.99000
  p95/active ratio checks False False dispatched, relaxed (includes direct), imports [589709, 27676085, 205497]
2 4.35124 27.74643 12.59079 34.90725 6.37667 8.02236 2.77244 1.20754 26.38971 7.31000 43.70000 57.06000
  p95/active ratio checks False False dispatched, relaxed (includes direct), imports [589709, 27676085, 205497]
3 4.45285 28.20537 12.50217 33.91658 6.33423 7.61683 2.71286 1.14754 25.75967 7.00937 38.71500 43.01000
  p95/active ratio checks False False dispatched, relaxed (includes direct), imports [589709, 27676085, 205497]
invalid attempts 0
browser-fast GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 107921 5174026 38401
browser-fast completed 24 visible, profile removed
browser-fast 24 frames 631296 identical vertices, worst fraction/MAE/peak 0.0 0.0 0.0 sha256 97f12b64e668d07cb3f1179f751328cae86336c81ffbfa76e7cc749f1f9f8dc8
counts GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 589709 27676085 205497
counts completed 132 visible, profile removed
browser-fast {'strict': 23735800, 'relaxed': 83074700, 'static': 107896, 'entry or callback': 25} fast x87 77.777653%
target counts [('_sinf', 51408), ('_cosf', 51408), ('_rlSetBlendMode', 1748), ('_rlViewport', 899), ('_ClearBackground', 473), ('_DrawLightMask', 425), ('_ceilf', 408), ('_DrawCircleGradient', 408), ('_ArenaFree', 236), ('_ArenaZero', 228), ('_ImageFromImage', 224), ('_Frame', 24), ('_rlLoadTexture', 21), ('_ArenaAlloc', 8), ('_entry', 1)]
top x87 [(('_rlVertex3f', 'relaxed'), 27611440), (('_DrawTriangleFan', 'relaxed'), 16550664), (('_UpdateLight', 'strict'), 13335300), (('_ComputeShadowVolumeForEdge', 'relaxed'), 12239276), (('_rlVertex2f', 'relaxed'), 8283432), (('_CheckCollisionRecs', 'relaxed'), 6297600), (('_rlTexCoord2f', 'relaxed'), 5346032), (('_CheckCollisionPointRec', 'relaxed'), 5326848), (('_cosf', 'strict'), 4009824), (('_sinf', 'strict'), 3958416), (('_DrawCircleSector', 'strict'), 761736), (('_DrawCircleGradient', 'strict'), 590784), (('_rlMatrixMultiply', 'relaxed'), 533120), (('_DrawRectanglePro', 'strict'), 533061), (('_rlEnd', 'relaxed'), 505374)]
counts {'strict': 127012911, 'relaxed': 447124964, 'static': 589576, 'entry or callback': 133} fast x87 77.877629%
target counts [('_sinf', 282744), ('_cosf', 282744), ('_rlSetBlendMode', 9308), ('_rlViewport', 4787), ('_ClearBackground', 2525), ('_DrawLightMask', 2261), ('_ceilf', 2244), ('_DrawCircleGradient', 2244), ('_ArenaFree', 236), ('_ArenaZero', 228), ('_ImageFromImage', 224), ('_Frame', 132), ('_rlLoadTexture', 21), ('_ArenaAlloc', 8), ('_entry', 1)]
top x87 [(('_rlVertex3f', 'relaxed'), 147411520), (('_DrawTriangleFan', 'relaxed'), 90017408), (('_UpdateLight', 'strict'), 73281724), (('_ComputeShadowVolumeForEdge', 'relaxed'), 67125604), (('_rlVertex2f', 'relaxed'), 44223456), (('_CheckCollisionRecs', 'relaxed'), 34467840), (('_CheckCollisionPointRec', 'relaxed'), 29297664), (('_rlTexCoord2f', 'relaxed'), 28512896), (('_cosf', 'strict'), 22054032), (('_sinf', 'strict'), 21771288), (('_DrawCircleSector', 'strict'), 4189548), (('_DrawCircleGradient', 'strict'), 3249312), (('_rlMatrixMultiply', 'relaxed'), 2871708), (('_rlEnd', 'relaxed'), 2641800), (('_DrawTexturePro', 'strict'), 1277760)]
frames 120 elapsed ms 2854.8187909999997 mean 23.790156591666666 warmup [ 53532, 2517420, 18576 ] all [ 535320, 25158543, 185824 ]
imports {
  config: 396,
  emscripten_get_now: 407744,
  glUseProgram: 23500,
  glBindFramebuffer: 4752,
  glViewport: 4752,
  glClearColor: 2508,
  glClear: 2508,
  glBlendFunc: 9240,
  glBlendEquation: 9240,
  glBindBuffer: 52294,
  glBufferSubData: 19016,
  glUniformMatrix4fv: 4754,
  glVertexAttribPointer: 19016,
  glEnableVertexAttribArray: 19016,
  glUniform4f: 4754,
  glUniform1i: 4754,
  glActiveTexture: 4754,
  glBindTexture: 11884,
  glDrawArrays: 2244,
  glDrawElements: 4886,
  glGetError: 132
}
samples 38887 JIT source position exact 11044 mapped 37302
x87-arithmetic 11851 30.475% 7.2502 ms/frame
x87-conversion 6274 16.134% 3.8383 ms/frame
registers 5563 14.306% 3.4033 ms/frame
x87-stack 4637 11.924% 2.8368 ms/frame
relaxed-fp 2673 6.874% 1.6353 ms/frame
guest-memory 2646 6.804% 1.6188 ms/frame
unknown 1942 4.994% 1.1881 ms/frame
x87-flags 1747 4.493% 1.0688 ms/frame
calls 775 1.993% 0.4741 ms/frame
dispatch 552 1.419% 0.3377 ms/frame
integer-flags 110 0.283% 0.0673 ms/frame
router-helper-setup 71 0.183% 0.0434 ms/frame
router-other 46 0.118% 0.0281 ms/frame
functions [('fx_real_store', 5905), ('body16782112', 5085), ('body16807344', 4328), ('result87', 3936), ('fx_soft', 2813), ('body16793936', 2636), ('plus87', 2332), ('', 1585), ('op523', 816), ('quotient87', 679), ('op1415', 653), ('body16794768', 597), ('op694', 573), ('__multi3', 387), ('op35', 337), ('body16803968', 318), ('op29', 305), ('page85', 256), ('body16807808', 238), ('body16807888', 228), ('body16781344', 211), ('op1408', 199)]
```

### Build 2 repair round 2 of 2 — PASS, stopped

The original Build 2 measurement and round 1 remain recorded as failures. No waiver or threshold changes. Round 2 passed the 5× original elapsed limit and 33.3 ms interval p95 in every trial. Worst ratio 4.23958×, worst p95 24.64 ms. The 50.86 ms peak in trial 3 is retained. All 12 measured runs passed the same focus, visibility and occlusion checks on their first attempts, subject to the X11 and compositor limitations above. The separate count build was used only for diagnostics. All release timing samples and visibility summaries are under measure/lights2/round2.

The generator now permits unreachable decoded NOP padding after checking all reachable depths. UD2 remains a synchronizing fault. The relaxed body can return one PC53 value through the real per-thread x87 stack. It lowers sign changes, absolute value and supported conditional moves, and inlines short, straight, balanced leaves with the same CW. Region redirection, the guest return slot, continuation checks and the synchronized slow path remain. Original and strict binaries stayed fixed. The native and browser fast captures again matched every vertex and pixel at 800×450, including the two overlay frames. These results validate the specific workload. Fast arithmetic still has narrower exponent range than x87, and the observer analysis assumes a closed program with no external x87 status inspection.

The full benchmark executed 565,159,725 fast and 8,978,150 strict x87 operations (98.436238% fast). Per-PC totals matched the pre-round diagnostic at every executed x87 site. Relative to that trace, 32,125,464 dispatcher invocations moved to sites with direct bindings. The remaining 21,504 include 21,371 static calls plus startup and 132 callbacks. The compiler can inline direct calls. The count measures elimination of the guest dispatcher, not machine CALL instruction counts.

```sh
export BUILD=lights2-r2
setsid --fork --wait prlimit --as=6442450944 bash measure/lights2/variant.sh
PYTHONPATH=measure/lights2 python3 -u -c "from check import check; check('fast','native'); check('fast','browser')"
python3 -u measure/lights2/trials.py
python3 measure/lights2/report.py
setsid --fork --wait prlimit --as=6442450944 bash measure/lights2/diagnostic.sh counts
BUILD=lights2-r2-counts python3 measure/lights2/diagnostic.py
driver-wasm-port/.venv/bin/python measure/lights2/count.py lights2-r2-counts

driver-wasm-port/.venv/bin/python measure/lights2/boundary_test.py
```
```text
empty call guard, live slot, unknown call, CW change and signed integer operands passed
scalar result, excess depth, unreachable padding and trap state checks passed
b3822bf8a2c094f72f8bfcf1b97afe994bcf7887aaf06ec67228cff9c00dc686  .bench/lights2-r2/timed/fast.exe
47a1cb96cea3ff0b030ad92f0abd94f82b59ba46c4bdb0ab685b58ed7db782bd  .bench/lights2-r2/timed/original.exe
dc02f633888daf2d7a4c3c67e0810bf1e3f7b2e1bd8be4a1f245cfc24730efd8  .bench/lights2-r2/timed/window.dll
19dbffd5ae9b33fc85bbcf7b6e5faa23c1e4aac594ce4be97477d1f56d354b5d  .bench/lights2-r2/web/direct.wasm
a1ee367148ae73bb72593e662a8b2f2002ef4dc8e49ceb098f090f8d7d10b83b  .bench/lights2-r2/web/fast.wasm
PE mode fast status elision allowed True
fused {'external continuation': 4, 'instructions': 7174, 'calls': 400, 'returns': 84, 'relaxed bodies': 30, 'max depth': 7, 'xmm locals': 0, 'external jump': 4, 'predicates': 25, 'strict fallback': 4, 'opaque': 3, 'entries': 83, 'inline leaf clones': 9, 'direct call sites': 271}
70 IAT bindings, no code mapped
native-fast BENCH 768 17 1 24 3300000 5022495 10000000  exit 0 leftovers 0 ms cpu 13.75000 wall 20.92706
native-fast PATHS 4224 5282874 38401
native-fast 24 frames 631296 identical vertices, worst fraction/MAE/peak 0.0 0.0 0.0 sha256 97f12b64e668d07cb3f1179f751328cae86336c81ffbfa76e7cc749f1f9f8dc8
browser-fast GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 4224 5282874 38401
browser-fast completed 24 visible, profile removed
browser-fast 24 frames 631296 identical vertices, worst fraction/MAE/peak 0.0 0.0 0.0 sha256 97f12b64e668d07cb3f1179f751328cae86336c81ffbfa76e7cc749f1f9f8dc8
trial1-win-original-1 BENCH 768 17 0 120 4100000 5833211 10000000  exit 0 leftovers 0 ms cpu 3.41667 wall 4.86101
trial1-win-original-1 X11 56 samples, focus lost 0 invisible 0 covered 0 max gap ms 10.907 window 1798441174442.4702 1798441175026.469
trial1-win-original-1 VALID
trial1-win-fast-1 BENCH 768 17 0 120 12800000 12920668 10000000  exit 0 leftovers 0 ms cpu 10.66667 wall 10.76722
trial1-win-fast-1 PATHS 21504 28273823 205497
trial1-win-fast-1 X11 125 samples, focus lost 0 invisible 0 covered 0 max gap ms 10.959 window 1798441180125.4585 1798441181417.456
trial1-win-fast-1 VALID
trial1-web-direct-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6)
trial1-web-direct-1 completed 132 visible, profile removed
trial1-web-direct-1 DOM 133 callbacks, events [[1798441186104.735, 'focus', True, 'visible'], [1798441186104.7551, 'focus', True, 'visible']] canvas intersections [[1798441186196.405, 1, True]]
trial1-web-direct-1 X11 192 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.270 window 1798441186397.595 1798441188397.4102
trial1-web-direct-1 {"active": 12.324875000057121, "p95": 17.729999999981374, "peak": 21.619999999646097, "tick": 3.071250000029492, "verify": 9.253625000027629, "paths": null}
trial1-web-direct-1 VALID
trial1-web-fast-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 21504 28273823 205497
trial1-web-fast-1 completed 132 visible, profile removed
trial1-web-fast-1 DOM 133 callbacks, events [[1798441189588.5598, 'focus', True, 'visible'], [1798441189588.605, 'focus', True, 'visible']] canvas intersections [[1798441189602.3499, 1, True]]
trial1-web-fast-1 X11 217 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.172 window 1798441190000.065 1798441192258.73
trial1-web-fast-1 {"active": 18.41699999998867, "p95": 24.640000000130385, "peak": 29.15499999979511, "tick": 9.927041666636553, "verify": 8.489958333352115, "paths": [21504, 28273823, 205497], "gl": 1.1670833333162591, "guest": 8.759958333320293}
trial1-web-fast-1 VALID
trial 1 native/orig 2.21502 web/orig 3.78872 web/direct 1.49430 p95 24.64000 PASS
trial2-win-original-1 BENCH 768 17 0 120 4100000 5252032 10000000  exit 0 leftovers 0 ms cpu 3.41667 wall 4.37669
trial2-win-original-1 X11 50 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.031 window 1798441193733.4307 1798441194258.4297
trial2-win-original-1 VALID
trial2-win-fast-1 BENCH 768 17 0 120 11500000 11771110 10000000  exit 0 leftovers 0 ms cpu 9.58333 wall 9.80926
trial2-win-fast-1 PATHS 21504 28273823 205497
trial2-win-fast-1 X11 113 samples, focus lost 0 invisible 0 covered 0 max gap ms 10.976 window 1798441199377.4192 1798441200555.4167
trial2-win-fast-1 VALID
trial2-web-direct-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6)
trial2-web-direct-1 completed 132 visible, profile removed
trial2-web-direct-1 DOM 133 callbacks, events [[1798441205265.845, 'focus', True, 'visible'], [1798441205265.8699, 'focus', True, 'visible']] canvas intersections [[1798441205364.93, 1, True]]
trial2-web-direct-1 X11 191 samples, focus lost 0 invisible 0 covered 0 max gap ms 17.207 window 1798441205540.99 1798441207544.76
trial2-web-direct-1 {"active": 12.556083333337059, "p95": 18.34500000020489, "peak": 19.78500000014901, "tick": 3.1275416666641833, "verify": 9.428541666672874, "paths": null}
trial2-web-direct-1 VALID
trial2-web-fast-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 21504 28273823 205497
trial2-web-fast-1 completed 132 visible, profile removed
trial2-web-fast-1 DOM 133 callbacks, events [[1798441208729.5652, 'focus', True, 'visible'], [1798441208729.6401, 'focus', True, 'visible']] canvas intersections [[1798441208900.0352, 1, True]]
trial2-web-fast-1 X11 218 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.142 window 1798441209121.8801 1798441211396.5552
trial2-web-fast-1 {"active": 18.55533333334218, "p95": 24.270000000018626, "peak": 28.239999999757856, "tick": 9.938541666666667, "verify": 8.616791666675512, "paths": [21504, 28273823, 205497], "gl": 1.1460416667396203, "guest": 8.792499999927047}
trial2-web-fast-1 VALID
trial 2 native/orig 2.24125 web/orig 4.23958 web/direct 1.47780 p95 24.27000 PASS
trial3-win-original-1 BENCH 768 17 0 120 4300000 5406095 10000000  exit 0 leftovers 0 ms cpu 3.58333 wall 4.50508
trial3-win-original-1 X11 52 samples, focus lost 0 invisible 0 covered 0 max gap ms 10.980 window 1798441212973.3914 1798441213514.3901
trial3-win-original-1 VALID
trial3-win-fast-1 BENCH 768 17 0 120 11700000 11970078 10000000  exit 0 leftovers 0 ms cpu 9.75000 wall 9.97507
trial3-win-fast-1 PATHS 21504 28273823 205497
trial3-win-fast-1 X11 115 samples, focus lost 0 invisible 0 covered 0 max gap ms 10.978 window 1798441218629.3796 1798441219826.3772
trial3-win-fast-1 VALID
trial3-web-direct-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6)
trial3-web-direct-1 completed 132 visible, profile removed
trial3-web-direct-1 DOM 133 callbacks, events [[1798441224512.6902, 'focus', True, 'visible'], [1798441224512.76, 'focus', True, 'visible']] canvas intersections [[1798441224599.77, 1, True]]
trial3-web-direct-1 X11 192 samples, focus lost 0 invisible 0 covered 0 max gap ms 11.222 window 1798441224768.1501 1798441226772.6802
trial3-web-direct-1 {"active": 12.447083333336439, "p95": 17.87999999988824, "peak": 21.209999999962747, "tick": 3.1642083333261932, "verify": 9.282875000010245, "paths": null}
trial3-web-direct-1 VALID
trial3-web-fast-1 GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 21504 28273823 205497
trial3-web-fast-1 completed 132 visible, profile removed
trial3-web-fast-1 DOM 133 callbacks, events [[1798441228101.505, 'focus', True, 'visible'], [1798441228101.535, 'focus', True, 'visible']] canvas intersections [[1798441228161.565, 1, True]]
trial3-web-fast-1 X11 219 samples, focus lost 0 invisible 0 covered 0 max gap ms 18.725 window 1798441228397.535 1798441230713.78
trial3-web-fast-1 {"active": 18.894958333321846, "p95": 24.579999999608845, "peak": 50.859999999869615, "tick": 10.424958333314862, "verify": 8.470000000006983, "paths": [21504, 28273823, 205497], "gl": 1.280374999771205, "guest": 9.144583333543657}
trial3-web-fast-1 VALID
trial 3 native/orig 2.21418 web/orig 4.19415 web/direct 1.51802 p95 24.58000 PASS
trial original_ms native_ms direct_ms fast_ms native/orig fast/orig fast/direct GL_ms guest_ms verify_ms p95_ms max_ms
1 4.86101 10.76722 12.32488 18.41700 2.21502 3.78872 1.49430 1.16708 8.75996 8.48996 24.64000 29.15500
  p95/active ratio checks True True dispatched, relaxed (includes direct), imports [21504, 28273823, 205497]
2 4.37669 9.80926 12.55608 18.55533 2.24125 4.23958 1.47780 1.14604 8.79250 8.61679 24.27000 28.24000
  p95/active ratio checks True True dispatched, relaxed (includes direct), imports [21504, 28273823, 205497]
3 4.50508 9.97507 12.44708 18.89496 2.21418 4.19415 1.51802 1.28037 9.14458 8.47000 24.58000 50.86000
  p95/active ratio checks True True dispatched, relaxed (includes direct), imports [21504, 28273823, 205497]
invalid attempts 0
browser-fast GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 4224 5282874 38401
browser-fast completed 24 visible, profile removed
browser-fast 24 frames 631296 identical vertices, worst fraction/MAE/peak 0.0 0.0 0.0 sha256 97f12b64e668d07cb3f1179f751328cae86336c81ffbfa76e7cc749f1f9f8dc8
counts GPU ANGLE (Intel, Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2), OpenGL 4.6) PATHS 21504 28273823 205497
counts completed 132 visible, profile removed
browser-fast {'strict': 2261667, 'relaxed': 104548833, 'static': 4199, 'entry or callback': 25} fast x87 97.882542%
target counts [('_rlSetBlendMode', 1748), ('_rlViewport', 899), ('_ClearBackground', 473), ('_DrawLightMask', 425), ('_DrawCircleGradient', 408), ('_ImageFromImage', 224), ('_Frame', 24), ('_rlLoadTexture', 21), ('_entry', 1), ('_CloseWindow', 1)]
top x87 [(('_rlVertex3f', 'relaxed'), 27611440), (('_DrawTriangleFan', 'relaxed'), 16550664), (('_UpdateLight', 'relaxed'), 13335300), (('_ComputeShadowVolumeForEdge', 'relaxed'), 12239276), (('_rlVertex2f', 'relaxed'), 8283432), (('_CheckCollisionRecs', 'relaxed'), 6297600), (('_rlTexCoord2f', 'relaxed'), 5346032), (('_CheckCollisionPointRec', 'relaxed'), 5326848), (('_cosf', 'relaxed'), 4009824), (('_sinf', 'relaxed'), 3958416), (('_DrawCircleSector', 'strict'), 761736), (('_DrawCircleGradient', 'strict'), 590784), (('_rlMatrixMultiply', 'relaxed'), 533120), (('_DrawRectanglePro', 'strict'), 533061), (('_rlEnd', 'relaxed'), 505374)]
counts {'strict': 8978150, 'relaxed': 565159725, 'static': 21371, 'entry or callback': 133} fast x87 98.436238%
target counts [('_rlSetBlendMode', 9308), ('_rlViewport', 4787), ('_ClearBackground', 2525), ('_DrawLightMask', 2261), ('_DrawCircleGradient', 2244), ('_ImageFromImage', 224), ('_Frame', 132), ('_rlLoadTexture', 21), ('_entry', 1), ('_CloseWindow', 1)]
top x87 [(('_rlVertex3f', 'relaxed'), 147411520), (('_DrawTriangleFan', 'relaxed'), 90017408), (('_UpdateLight', 'relaxed'), 73281724), (('_ComputeShadowVolumeForEdge', 'relaxed'), 67125604), (('_rlVertex2f', 'relaxed'), 44223456), (('_CheckCollisionRecs', 'relaxed'), 34467840), (('_CheckCollisionPointRec', 'relaxed'), 29297664), (('_rlTexCoord2f', 'relaxed'), 28512896), (('_cosf', 'relaxed'), 22054032), (('_sinf', 'relaxed'), 21771288), (('_DrawCircleSector', 'strict'), 4189548), (('_DrawCircleGradient', 'strict'), 3249312), (('_rlMatrixMultiply', 'relaxed'), 2871708), (('_rlEnd', 'relaxed'), 2641800), (('_DrawTexturePro', 'strict'), 1277760)]
```

```sh
python3 measure/lights2/reconcile.py
```
```text
round 1 x87 total 574137875 delta executed sites 0
prior dispatcher calls 32146968 removed 31557259 at direct sites 31557259 additional 0 remaining 589709
round 2 x87 total 574137875 delta executed sites 0
prior dispatcher calls 32146968 removed 32125464 at direct sites 32125464 additional 0 remaining 21504
```

### Standalone selection with the generator frozen at 24f3eda — awaiting choice

The generator source is pinned to 24f3eda454a45b0df7ff3a2badd0077efe6cea28. Use a clean git archive of its measure/full tree for generation and verify the external MIT lift.py digest with [inventory.py](measure/standalone/inventory.py). Keep runtime bindings separate. No candidate build, execution, translation or repair has occurred.

[Static report](measure/standalone/imports.txt) lists every ordinary and delay import by DLL, executable hashes, incompatible directories and arithmetic mnemonic counts. These are official upstream i386 PE32 artifacts. Counts cover linear disassembly of add/subtract/multiply/divide/square root, including libraries and possible inline data. They cannot establish hot-path execution. Dynamic loads and transitive DLL dependencies are outside the import counts. All three have a TLS directory excluded by [blind discovery](measure/full/blindpe.py). B and C also have base relocations, C has debug metadata. A source build must preserve required thread initialization. Never strip live TLS to evade a check.

- **A. [XaoS 3.7](https://github.com/xaos-project/XaoS/tree/release-3.7)**. GPL-2.0-or-later per README.md. Replay a procedural fractal zoom with palette changes. The i386 path in src/engine/fractal.c requests extended precision via _control87. Orbit decisions and reuse of previous rows in src/engine/zoom.c can propagate a single rounding discrepancy. The release EXE has no direct pthread creation import. Enable the experimental --with-pthread=yes path from configure.ac and verify actual worker activity in src/util/thread.c. Direct imports include StretchDIBits, complex GSL functions, PNG, iconv and gettext.
- **B. [The Powder Toy v100.1.400](https://github.com/The-Powder-Toy/The-Powder-Toy/tree/v100.1.400)**. GPLv3 per LICENSE. Recommended. Use the non-Steam offline build with a seeded, locally generated particle field, heat, air and gravity. src/gui/game/GameView.cpp hands a simulation snapshot to a renderer thread. src/simulation/gravity/Fft.cpp uses a separate FFT worker. Synchronization, C++ exceptions, element callbacks and numerical drift all affect the state and pixel comparison. Imports include CreateThread, _beginthreadex, WaitForMultipleObjects, GDI, COM, sockets and certificate APIs. The proposed offline build uses x86_sse=none and disables HTTP.
- **C. [POV-Ray v3.8.0-alpha.11272893](https://github.com/POV-Ray/povray/tree/v3.8.0-alpha.11272893)**. AGPL-3.0-or-later per source/core/render/trace.cpp. Use an original procedural scene with moving camera, reflections and refraction. Count only completed images as frames. source/backend/scene/view.cpp queues trace tasks and manages a control thread. Recursive rays, virtual intersections, exception handling and variable tile completion times stress both correctness and the frame budget. Windows imports include StretchDIBits, CreateThread, thread waits, timer queues, PSAPI and WinINet. The Win32 development binary is an update for an existing installation. Use the tagged source for the experiment. Its release binary has mostly SSE arithmetic, so explicitly select IA32 scalar math for the Win32 rebuild.

No raylib dependency found in the inspected code or import lists. Use only offline procedural inputs with no DRM, user saves, external artwork, music, fonts or bundled sample scenes required for the benchmark. Keep third-party artifacts local. Use i686 -mfpmath=387 -mno-sse -mno-sse2 or the equivalent /arch:IA32 and verify the rebuilt application math in disassembly. The release inventory is separate from the chosen build's import list.

After choice, hold back the map and symbols from discovery. Record the first attempt and raw evidence before any fixes, including any blocker and unmeasured gates. Score found, missed and false entries against the map, compare deterministic state and frames, then run three timing trials if possible. Require matching output, translated/original <= 5x in every trial and browser p95 <= 33.3 ms. Only runtime imports may be added.

Reproduction from repository root (static inspection only)

```sh
mkdir -p .bench/shortlist2
(
  cd .bench/shortlist2
  for ref in xaos-project/XaoS/release-3.7 The-Powder-Toy/The-Powder-Toy/v100.1.400 POV-Ray/povray/v3.8.0-alpha.11272893
  do
    curl -fsSL "https://codeload.github.com/${ref%/*}/tar.gz/refs/tags/${ref##*/}" -o "${ref##*/}.tar.gz"
    tar xzf "${ref##*/}.tar.gz"
  done
  curl -fsSLO https://github.com/xaos-project/XaoS/releases/download/release-3.7/XaoS-3.7-win32.zip
  curl -fsSLO https://github.com/The-Powder-Toy/The-Powder-Toy/releases/download/v100.1.400/powder-v100.1.400-x86-windows-mingw.exe
  curl -fsSLO https://github.com/POV-Ray/povray/releases/download/v3.8.0-alpha.11272893/povray-3.8.0-alpha.11272893-av719-Win32.7z
  unzip -jo '*.zip' '*.exe'
  7z e -y '*.7z' '*.exe' -r
)
driver-wasm-port/.venv/bin/python measure/standalone/inventory.py .bench/shortlist2/{xaos,powder-*,pvengine32}.exe > measure/standalone/imports.txt
```

### XaoS 3.7 step 1 — original PASS

Tagged release-3.7 archive with MinGW GCC 12 i686, -O2 -mfpmath=387 -mno-sse -mno-sse2 -mno-mmx, pthreads and long double. The tag's configure script still prints 3.6. No PNG writer, translations or optional user formula parser. The Windows UI, built-in formulas, filters, engine and pthread scheduler are linked. A benchmark branch in ui_init runs after parameter parsing and thread startup. [Replay](measure/xaos/replay.c) drives the existing uih context, renderer and palette, copies every 32-bit row and presents it with StretchDIBits. No external scene. The two-thread zoom uses the same 320×180 client area for 60 frames, centered at (-0.743643887037151, 0.13182590420533), width parameter 0.65 multiplied by 0.96 each step. Constant 33333 µs step, 170 iterations, interior mode 1, no guessing or time-dependent interruption. Full recalculation follows the upstream slow animation path.

Calibration at 480×270 completed the images but failed on exit. Returning from ui_init ran into the uninitialized interactive driver. The benchmark branch now exits with the replay status. [Calibration](measure/xaos/calibration.csv) also showed main CW 0f7f and worker 037f. The pthread predates make_fractalc, so replay copies the exact engine-selected word to the existing worker once. The engine's extended precision and rounding toward zero are retained. Every frame samples both words and thread IDs through XaoS's own dispatch. Both threads accumulate CPU time. The timing window covers view setup through row copy, excluding display, capture writes and clock probes on other threads. Wine CPU counters have 10 ms granularity, so use run averages. Wall is QPC elapsed per render, not browser cadence.

[Raw summary](measure/xaos/original.txt), [run 1](measure/xaos/run1.csv), [run 2](measure/xaos/run2.csv), [run 3](measure/xaos/run3.csv) and [disassembly and hash checks](measure/xaos/audit.txt). SSE check covers the final linked image and supplied winpthread DLL, not Wine system libraries. Each run has 60 distinct frames and an identical complete byte stream. No leftover processes. Keep .bench/xaos/blind/xaos.exe unchanged from here on. The oracle map and unstripped image stay outside blind.

```sh
bash measure/xaos/tools.sh
setsid -w bash measure/xaos/build.sh
python3 measure/xaos/original.py
bash measure/xaos/check.sh
```

### XaoS 3.7 FIRST ATTEMPT — FAIL at discovery

One invocation of `setsid -w bash measure/xaos/attempt.sh first` on the hash-locked original, using the git archive of 24f3eda. [Full traceback](measure/xaos/first.txt). emit.py:16 → flatpe.py:12 → blindpe.py:89. The COFF check rejected PointerToSymbolTable 0xDC800 with zero symbols. GNU strip retained the 14-byte string table containing the long section name .eh_frame. The generator never reached the TLS or relocation check. No predictions or generated code, so discovery counts, frame comparison, ratios and browser p95 are unavailable. No map supplied, no program changes or retries. This result stands independently of later rounds.

### XaoS round 1 of 2 — FAIL

Added section-name-only COFF validation, preferred-base relocation validation and TLS loader metadata with callback discovery and a required runtime binding. No rebasing or automatic TLS initialization is assumed. The synthetic fixtures passed. The [real attempt](measure/xaos/round1.txt) failed earlier in that new code at pelayout.py:30. File-backed pefile uses mmap, which lacks the bytearray test fixture's index method. The SHA-256 check passed. No predictions or executable were produced. Matching output, three speed ratios and browser cadence are blocked.

Build 2 regression also **FAIL**. Both regenerated fast artifacts match the previous hashes. Native and browser matched all 24 frames and 631296 vertices, but all three valid web/original ratios exceeded 5. Browser p95 passed in each. [Commands and metrics](measure/xaos/regression1/log.txt), [raw timings](measure/xaos/regression1/timings.csv) and [visibility](measure/xaos/regression1/visibility.csv). The XaoS frontend failure does not explain timing variation in byte-identical Build 2 artifacts.

```sh
setsid -w bash measure/xaos/attempt.sh round1
bash measure/xaos/regress.sh 1 > .bench/xaos/regress1.log 2>&1
bash measure/xaos/record.sh 1
```

### XaoS round 2 of 2 — FAIL, repair limit reached

The real mmap now uses a bounded find with an explicit unterminated-string error. Added file-backed-interface fixtures. For images with HIGHLOW relocations or TLS, discovery follows direct control from mandatory entry and TLS roots and considers indirect target hints from relocated data and instruction immediates. A failed speculative decode rolls back. Sparse marks govern fusion. Unrouted targets remain holes. The preferred base is required, with no rebasing. Legacy transcendental operations lacking exact extended lowering now produce explicit traps in standalone translation. No binary edits, new original builds, input changes or precision reductions after FIRST ATTEMPT.

[Generation](measure/xaos/round2.txt) completed. [Scoring](measure/xaos/score.txt) reads saved predictions before opening the held-out map. The GNU .text map lists global definitions only. Of 553 addresses, 499 matched, 54 were missed and 720 predictions had no global label. The unstripped same-link nm listing confirms 618 of those extra entries. Including local and global underscore-prefixed text labels, excluding section labels and constructor/destructor list markers, gives 1117 found, 80 missed and 102 apparent false positives. All 102 came from isolated aligned relocation targets. These can be internal switch cases. The combined labels are a cross-check, not a perfect oracle. Of 80 missed, 37 still have generated switch arms and 43 do not. See [per-address evidence](measure/xaos/discovery.csv). No map or original symbols were input to generation.

[Compilation](measure/xaos/units.txt) succeeded for 43/43 C units per target, then the runtime binding check failed. Both object sets require require_pe_tls, a guard introduced in round 1. The [TLS plan](measure/xaos/loader.json) preserves the template, index and two callback addresses. Neither host implements the required per-thread allocation, initialization and callback lifecycle. The standalone runtime also lacks the Windows/CRT/pthread adapters for this application. The [214 static import slots](measure/xaos/imports.txt) are not a count of executed imports. [46 explicit trap sites](measure/xaos/traps.tsv) include unsupported extended operations, TZCNT and an original UD2. None was dynamically tested. No executable was linked. No translated frames, speed ratios or browser p95 exist, and no projected performance is substituted. Gate failed before comparison.

```sh
setsid -w bash measure/xaos/attempt.sh round2
driver-wasm-port/.venv/bin/python measure/xaos/score.py
setsid --fork --wait prlimit --as=4294967296 python3 -u measure/xaos/units.py
bash measure/xaos/regress.sh 2 > .bench/xaos/regress2.log 2>&1
bash measure/xaos/record.sh 2
```

Build 2 regression round 2 — **FAIL**. Native and browser matched all vertices and pixels again. The three web/original ratios were 5.53670, 5.32489 and 5.37461, with browser p95 of 19.390, 18.235 and 19.730 ms. No invalid runs. The original took 2.666–2.736 ms wall, while the browser active time included 7.261–7.333 ms outside the render tick. Retained that cost and the original gates. Rebuilt native and Wasm hashes still match the pre-XaoS Build 2. [Full regression log](measure/xaos/regression2/log.txt), [all timing samples](measure/xaos/regression2/timings.csv) and [visibility](measure/xaos/regression2/visibility.csv). Stop after two rounds.

## Standalone closeout

The separate local repository `standalone-pe-wasm` has a fresh root `a1f814a` and evidence commit `f4e5a79`. See its REPORT.md, FILES.txt and evidence/clone.txt. No remote or publication. No further repairs or speed trials.

The Build 2 ratio regression stands. In the saved passing set versus the pooled later sets, mean original elapsed time dropped more in percentage terms than mean translated Wasm active time. The timed artifacts have identical hashes. The reason for the absolute timing shifts is unestablished. Run `python3 summarize.py` in the new repository to verify every trial from the archived samples without running a benchmark.

The clean clone built both raylib configurations and passed the native and Chrome strict and fast comparisons. This closes packaging and correctness checks only. Build 1 remains failed with its limited waiver, Build 2 regression remains failed without a waiver, and XaoS remains blocked at runtime binding. No earlier gate decision changed.
