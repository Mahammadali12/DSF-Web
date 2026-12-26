# Driver San Francisco browser handoff

Updated 2026-12-26. Keep this file current after each verified change. The goal is playable offline Story missions, entirely client-side. Leave the separate native-port bridge alone.

## Current state

### Dec 26 callback coverage after e1fb560

Chrome loaded nine of the optional modules (108,000 entries, 394 ms in total) and continued beyond the previous return-site stops. It reached 3,008,860,354 blocks before missing 0xb216c0, a callback passed as an immediate at 0xaba4ed. The offline compiler now looks for this pattern in the supplied image and keeps connected callees and returns close in its module order. All 21 modules with 237,672 entries passed linking tests, including coverage of both 0x77e9c4 and 0xb216c0. Use `DSF_STEER=1 DSF_LONG=1 node tests/navigate.mjs` for the longer browser route. The steering pulses follow block 3 billion.


### Dec 26 direct calls and lazy Wasm linking

* The main module uses direct Wasm tail calls on statically known exits, with the original guest stack and precise fuel accounting. Direct-call regressions cover the 0x67a1f1 stop. A typed array index and fixed argument paths reduce JavaScript dispatch work for Windows and D3D9. Both Chrome startup checks passed. Use `make test` in driver-wasm-port to rebuild the entire set, then `.venv/bin/python server.py` and [open the local game](http://127.0.0.1:5192/).
* The main module contains 281,093 entries. An additional 221,507 entries are in 20 locally built Wasm modules fetched on demand, including 0x77e9c4 where the main image alone stopped after 2.78 billion blocks. Tests verified all modules, out-of-order loading, integrity failure and execution of an original guest return. Restart older servers so their allowlist recognizes these modules.
* Chrome on Intel Vulkan with the offline test finished reached 181 distinct frames in 39.212 s over checkpoints 11–16, **4.59 FPS**, p95 323.91 ms and p99 382.05 ms. Every interval still exceeded 100 ms. This is a short Story measurement. There is no 30 FPS qualification. Continue with the [measurement log](../driver-wasm-port/PERFORMANCE.md).
* A separate six-billion-operation Node test looped movie 2. The harness now retries Enter at that stage and waits for movie 3 to close before applying throttle. A budget stop alone is never a driving result.


### Dec 26 physical 540p and script callbacks

* 87d2754 reached a new indirect call at 0x5fba50, the script math floor callback. The offline build now picks up 2,023 extra named callbacks, tests four math entries, and groups more direct branches. The worker vector routines are covered by new Unicorn fixtures. All 257 reference executions passed.
* WebGPU now uses 960×540 for full-size 1280×720 scene targets and scales the viewport, scissor and blits. The guest still sees a 720p adapter. Chrome reported gpu.worldSize of 960×540, and the car, traffic and minimap remained visible. Use `?fullSize` to compare the original rendering size. The optional detail guard correctly declined the older profile because the first threshold was already ten times larger on this install.
* Checkpoints 11–16 after these changes gave 182 different images over 40.875 s, **4.43 FPS**, p95 333.9 ms and p99 434.2 ms. Still far below 30. The measured window ends before the separate CPU profiling test.


### Dec 26 independent driving measurements and switch coverage

* Chrome with Intel Vulkan on the 6b82e49 build reached the freeway objective. Holding Up produced 180 distinct canvas uploads in 43.62 seconds, **4.10 FPS**, p95 381.2 ms, p99 417.7 ms. The car, traffic and HUD are visible. This short window misses every pacing target. The run later stopped at 0x439321 after 2,874,926,791 translated blocks.
* The stop is an indexed jump at 0x4392f6. The offline compiler now discovers 4,845 extra switch targets on this PE and tests all 13 arms of this dispatch. The new build has 257,092 blocks. Rebuild with `make test` under driver-wasm-port. Logs and screenshots stay local. Measure two visually verified checkpoints with `node tests/measure.mjs 11 16 build/first-drive`.
* The CPU accounts for about 187 ms of each 244 ms interval. Profiles in tests/profile.mjs separate main, math worker and render traffic. Most time goes to translated code. An optional `?lowDetail` applies the earlier moving-model thresholds in guest RAM after checking the entire original profile. A single 960×540 adapter mode failed before device creation. Keep the 1280×720 adapter mode and check graphics.backbuffer separately from the 960×540 output canvas.


### Dec 26 CPU and browser measurement

The city, vehicle, HUD and freeway objective are visible on the independent port in the Dec 25 isolated Chrome trace. That run later stopped at 0xb4cc34. The previous handoff included 6 billion offline operations and a separate browser trace. The local checkpoint for that code is 1f7fc16.

* Added the missing target and grouped 162,558 of 245,092 guest blocks into direct-branch regions. Run `make test` in driver-wasm-port. The new tests passed 203 differential executions and 79 fuel and fault cases. The measured speed ratios for two isolated loops were 2.42× and 1.07×. See [performance](../driver-wasm-port/PERFORMANCE.md).
* `node tests/browser.mjs` passed two Chrome startup runs. `node tests/navigate.mjs` now records pixel fingerprints and timestamps for completed 3D canvas uploads outside movies, saves screenshots at checkpoints and releases throttle and Enter at the end. Keep generated images and traces in ignored build/. No verified five-minute 30 FPS run.

### Dec 25 Wasm and WebGPU

Use [the independent port](../driver-wasm-port/ARCHITECTURE.md) on branch codex/driver-native-wasm. Chrome on this hybrid GPU left direct canvas output transparent despite completed GPU work. The default now uses a three-buffer local WebGPU readback path to the page. Smoke tests need a visible canvas. The previous trace's 128,419 skipped draw calls were caused by filtering all effects outside four frontend programs.

* Fixed the CTAB bounds, updated permanently locked movie planes, and moved video output onto the actual indexed SM3 game draws. The shader translator and parameter reader now compile all 106 initial world shader/layout combinations from a local trace. WebGPU handles multiple streams, offscreen targets, depth, scissor, blend, samplers and blits. A 24 MiB upload arena filled midway through a large scene. Submission can now split a frame at a draw boundary.
* The native MDXN package reader fix now uses the guest's Wasm constructor. The regional queue passed its old 16,384-entry overflow. Additional opcode, Win32 time and indirect target coverage enabled a Node discovery run of 2.59 billion blocks. Build output is private. See [the graphics notes](../driver-wasm-port/GRAPHICS_BACKEND.md).
* Use the dedicated CDP profile at 9232 and run node tests/browser.mjs or node tests/navigate.mjs inside driver-wasm-port. Visible intro and loading screens verified. The worldPresents counter also includes hidden renders under loading screens. It cannot be used as driving FPS.

### Dec 24 independent Wasm port

Work is on branch `codex/driver-native-wasm` in [driver-wasm-port](../driver-wasm-port/ARCHITECTURE.md). The original BottleShip and Boxedwine trees remain available for comparison. Run `make setup`, `make inventory`, `make test` there and start `.venv/bin/python server.py`. Open http://127.0.0.1:5192/ in WebGPU Chrome. Port 5174 is the older implementation. See [roadmap](../driver-wasm-port/ROADMAP.md) for the diagnostic commands.

* The PE entry now reaches the game's movies as WebAssembly. A guest filesystem parent directory error caused the earlier pure virtual cleanup failure. Corrected import stack sizes and texture dimensions, added virtual memory, thread switching, input, DirectSound buffers and Bink decode. The only component required from the reference browser checkout is a standalone FFmpeg Wasm file at build time.
* Chrome verified 12 WebGPU video completions on two startup runs. The warm run had 106 OPFS hits with zero server bytes for game assets. Node idle reached 1.79 billion blocks looping the second movie. Escape and Enter through the input runtime closed both movies, then reached GetFileAttributesExA at 544 million blocks. That call now has an implementation.
* No independent gameplay frames so far. D3D requests and video output cannot measure driving. Keep the original 540p, five-minute gate. The earlier Boxedwine attempt produced 71 city frames in about 97 seconds with p95 1698.1 ms before failure. BottleShip's best earlier gameplay result was 5.98 FPS.

### Dec 22 Boxedwine progress

Chrome on Intel Vulkan reached Story → New Game, played the introduction and drew the yellow car, HUD, traffic and city at 1280×720. This is a second browser engine. No 30 FPS claim. Keep the working BottleShip route available.

* With the default per-thread canvas Wine presented black frames, passing empty texture handles into WebGL. Low render quality alone had no effect. Sharing the WebGL canvas and disabling the Wine D3D command stream worked with `BOXEDWINE_WEBGL_THREAD_CANVAS=0` and `WINE_D3D_CONFIG=renderer=gl,webgl=1,webgl_glsl_es=1,csmt=0`. Omitting the WebGL flags replaces Boxedwine's defaults and causes a null call during startup.
* Chrome then rendered the loading screen and crashed opening the frontend. WineD3D reported unexpected location TEXTURE_RGB and read address 4 at RVA 0xeaeb0, decompress_bc3+0x6d. WebGL cannot read back the original compressed blocks. The patch in `boxedwine/webgl.patch` keeps unscaled same-format compressed uploads in system memory for Wine's existing upload-on-bind path. The rebuilt WineD3D reached Story without this fault. Current overlay sets RenderQuality and AntiAliasing to 0 at 1280×720. The original bundle and game are untouched.
* The working test uses Boxedwine Web build 28, Emscripten 7.0.5 and Wine 11 commit db11d0fe with the 85 production patches in Boxedwine's v63 inventory. Only the graphics module inside the private Wine image is replaced. The build uses a temporary symlink because Wine's build tools split the compiler path at spaces. No native game process is involved.

Launch sequence in the Dec 22 isolated Chrome run with the Intel Vulkan variables from below and `--use-angle=vulkan --enable-features=Vulkan`. Click inside the canvas, press Escape at the logos and use Enter for Story and New Game. Wait until the cinematic starts before using Enter twice. The loading screen returned, then the city appeared after ~80 s. A cold launch with manual navigation took about six minutes overall. Chrome had requested ~420 MB cumulatively (7.8 s of XHR and conversion) when the city appeared, with ~2 GB Wasm heap. The opening cinematic is not a gameplay frame test.

Use `node boxedwine/drive.mjs` with a separate local Chrome profile on debugging port 9231 once at the driving objective. It holds ArrowUp, allows 30 s warm-up and measures 180 s of actual WebGL transfers. Inspect before.png, start.png, end.png and result.json in the printed runtime directory. Check for motion, route prompts and rendering errors. Particle effects and cutscenes also trigger canvas transfers.

### Dec 21 local browser alternative

The fastest verified Story run is still BottleShip at 5.98 FPS. A separate experiment in `boxedwine/` runs [Boxedwine Web 26R2](https://github.com/danoon2/Boxedwine/releases/tag/26.1.1) with Wine 11, a multithreaded x86-to-Wasm JIT and a WebGL2 backend. All guest execution stays in the tab. The Python process on 127.0.0.1:5191 serves local files only. There is no native renderer or video transport. Keep BottleShip available at port 5174.

The launcher indexes the stored ZIP64 members of `driver-sf-full.wgb` and mounts 591 files, with 256 KiB reads and a 64 MiB cache. Guest Documents configuration is copied into memory. There is no save persistence yet. Chrome's synchronous XHR decoded a block starting with FE FF as Unicode. A sentinel byte on the wire fixed that. Browser SHA-256 checks then matched the originals for both Driver.exe and ubiorbitapi_r2_loader.dll.

Stock Web build 28 stopped during DLL initialization with c000001d at 7bfd697c, RVA 2697c, instruction 66 0F CE. The [pinned engine source](https://github.com/danoon2/Boxedwine/tree/f64bb0bcf24df3cba50a2fce06ee60f9c9631622/project/emscripten) has missing decoder entries for 16-bit BSWAP. A standalone probe on this i5-1135G7 cleared the low word and preserved the high word. The local emulator patch emits MOV r16,0 for these eight entries, without consuming an immediate or modifying the game. The new build links with Emscripten 7.0.5 after switching glClearDepth to the GLES2 float entry point. The pthread message IDs come from the SDK as this revision otherwise emitted legacy strings and Chrome dropped worker messages. For the subsequent Story launch see Dec 22 above.

The first rebuilt Chrome launch passed 7bfd697c. It then raised c0000005 at 7bfd96d6 with write address 7bfde7ca. The instruction 66 0F B7 06 is a MOVZX word load from [ESI]. Boxedwine decoded it as a store. Updated the decoder to use the word load for 16-bit operands of 0F B7 and 0F BF. Chrome passed both faults after rebuilding and reached the Wine game window.

### BottleShip baseline

The browser boots into Story and accepts acceleration, steering, braking, reversing, pause/resume and camera changes. In the Dec 20 run the car crossed the bridge, cleared the first yellow route marker and drove up the freeway ramp. The ramp marker disappeared. No mission-complete screen or next objective was verified. The Dec 21 speed build retested city driving and pause/resume in a fresh test profile. It remains too slow for comfortable driving: the final 180 s uninstrumented run averaged 5.98 FPS. Do not count this as a completed mission.

## Dec 21 evening follow-up

Resumed at BottleShip `3966064` and v86 `b50ef26c`. OpenCode’s later 10 s trace is in `logs/driver/trace-city1.json.gz`. In its emulator worker, cycle_internal accounted for 6.0% of self-time and g00bc7002 for 4.2%. The earlier 29.7% instruction share on two pages does not amount to 29.7% of wall time. The trace's eight hottest units covered 26.8% of guest execution time excluding engine overhead. Even removing all of that 26.8% would only yield a 1.37× speedup in guest execution. Reaching 30 FPS from 5 FPS requires saving 83% of the whole frame.

### Reproduction

BottleShip `b8f6235` adds the isolated launch runner. Both harness files passed a standalone strict TypeScript check with Bun types. Use the existing development server on localhost:5174. From `driver-sf-web/bottleship`, run this on the test laptop. Chrome starts with its own temporary profile and debugging port. The runner opens Story, sends the same Enter and mouse inputs, waits for the city, verifies direct bitmap presentation, then invokes the existing driving benchmark. Keep the server and browser foreground workload consistent. Do not run tests, builds or other guests during the timing window.

```sh
VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.x86_64.json \
VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/intel_icd.x86_64.json \
bun tools/harness/perf/driver-sf-cold.ts
```

Append `--profile` for a separate instrumented launch. The normal run uses 30 s warm-up and 18 ten-second windows of throttle input. Check the first and last screenshots, actual power source, hash and `complete` before comparing. Logs, startup timing, power readings, screenshots and interval data are under ignored `logs/driver/cold-*/`. Startup time is the scheduled check for a rendered city, an upper bound on first playable time. Initial experiments used separate run directories.

The first Story objective is available in a fresh profile. Free Drive was not unlocked. The same camera, car and initial marker are visible, but traffic and impacts produce different end positions. The throttle stays held even after a collision. Treat these as route-dependent gameplay samples. They do not establish a matched Free Drive test, a full mission or a clean drive at speed.

Append `--low-quality` to change only `RenderQuality` from 2 to 0 in that profile's overlay. The runner flushes the file, reloads, checks the value and records the guest-visible graphics.ini. The extra boot adds 36 s. This confirms the file contents, without assuming the engine honours every setting.

### Measurements on Intel Iris Xe, 1280×720

Each row contains 180 s of uninstrumented driving after warm-up. Frame times in ms, window range in FPS across 18 ten-second samples. Power was observed at launch, before warm-up and after driving for the last two runs. The candidate switched from battery to AC around the start of measurement.

| Build and power | City check (s) | Frames | Mean FPS | Window range | p50 | p95 | p99 | Max | Over 100 ms |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| Stock, battery | 183.9 | 792 | 4.39 | 3.79–4.79 | 215.0 | 377.5 | 477.9 | 1256.8 | 756 |
| JIT candidate, mixed | 183.4 | 900 | 4.99 | 4.48–5.69 | 192.0 | 330.2 | 387.9 | 438.5 | 821 |
| Stock, AC | 183.4 | 927 | 5.14 | 4.49–6.39 | 182.6 | 334.9 | 389.9 | 456.5 | 806 |
| Stock, AC, quality 0 | 219.5 | 964 | 5.35 | 4.59–5.79 | 176.8 | 308.4 | 356.1 | 423.8 | 869 |

All four runs reported complete D3D9 intervals. The low-quality run finished 0.21 FPS above stock on AC, with 869 of 963 intervals above 100 ms. The car ended against a different wall in each AC test. This does not justify a permanent settings change. None came close to the requested 30 FPS average or 33.3 ms p95. The CPU build, graphics, audio, saves and game files remain unchanged.

Logs in table order are `run-1797867663909`, `run-1797868078791` (startup log `cold-1797867895311`), `cold-1797868301158/run` and `cold-1797868695679/run`. The AC stock run counted 927 canvas presents vs 926 guest submits. The split renderer may complete a queued frame after the start mark. The benchmark uses the canvas serial and verifies the interval count. The previous OpenCode 5.98 FPS result below remains useful for showing run-to-run variability.

### JIT and ahead-of-time compilation

Tried one branch for already validated grouped reads/writes, removed redundant frame masks on those members, avoided initializing translation locals written by every path, and used a single unaligned v128 load/store for checked 16-byte reads. Candidate SHA256 `5330117a837be4082916374cf50def8ad8be5c9d9851cc8f2bfd86a1ab649f5b`. The source experiment is temporary in `/tmp/dsf-lab/vendor/v86/src/rust/codegen.rs`. It passed sse3-absolute, 66 SSE/flags cases, 32 page-fault/restart cases, jit-smc-bail-diff and three seeds each of jit-guard-group-diff and jit-guard-group-transparent-diff. Six samples per arm of the local guestbench fixtures, 600,000 iterations, guard groups enabled, returned identical checksums. Median ns/iteration fell from 23.16 to 19.77 for 80% stack operands, 19.33 to 18.65 for 20%, and 9.22 to 9.18 for a 48-node heap walk. Those microbenchmarks showed no clear transferable gameplay gain. Reverted to the original `b50ef26c` Wasm before testing quality.

The live AOT cache in `src/worker/core/cpu/aot-cache.ts` captures existing JIT output. Checked the separate `tools/aot/lib/decode.mjs` on the executable using the 30 counted block starts and instruction lengths from the earlier two-page guestBlocks report. For this PE, .text starts at VA 0x401000 and file offset 0x400. Subtract 0x400c00 when indexing the file. Only 240,096,618 of 413,992,795 weighted instructions (58.0%) were in blocks decodable from start to finish. The 139-instruction block at 0xbc7002 decoded. The dirty check at 0xbc7314 stopped at 0xbc7348, and 0xbc737b stopped on its first instruction. This checks feasibility on a small subset. It cannot predict the speed of a full AOT port. A future compiler experiment needs to handle SIMD and measure dispatcher returns as well as the register-copy loop.

## Dec 21 CPU profile and repairs

Start in `driver-sf-web/bottleship`. The baseline for this pass was `49ddb16`. It already had the aligned effect setter reads, Linux NVIDIA adapter fallback, direct city bitmap output, moving model LOD adjustment and reduced mixer load. See the historical experiments below. No changes were made to Driver.exe, its assets or native-port.

- `83dd799` handles BinkDoFrameAsync and BinkDoFrameAsyncWait through the synchronous decoder, including already-completed skipVideo sessions. The game's call at 0x84f987 compares EAX against 1. Its poll at 0x84fbd6 tests for nonzero completion. The stalled run had a live 5167/5167 stream and both imports went to fallback stubs. Three launches stalled before this change on this pass, including two fresh profiles. It does not prove an existing saved profile is repaired.
- Reviewed the [WinHTTP exports](https://raw.githubusercontent.com/wine-mirror/wine/master/dlls/winhttp/winhttp.spec) and the demangled Orbit imports using the [x86 thiscall convention](https://learn.microsoft.com/en-us/cpp/cpp/thiscall?view=msvc-170). Corrected the stack argument counts and RET sizes. The Orbit descriptors alone do not establish which DLL the game loads. The CTAB reader now rejects a truncated read even if the memory accessor returns a short view. Tested 0x7fff DWORD comments, bogus CTAB inside debug payloads, truncated and empty comments.
- `7e6d7a3` and `9d27466` use v86 `b50ef26c` on local branch `codex/driver-simd`. The register forms of MOVMSKPS and MOVMSKPD previously ended the JIT block and spilled the registers. Now the JIT emits Wasm i32x4.bitmask / i64x2.bitmask. PCMPEQD uses i32x4.eq for XMM source or memory. Invalid memory forms of MOVMSK still raise #UD. Rust 1.90.0 with wasm32-unknown-unknown built the tracked Wasm from source. The installed 1.80 toolchain is too old. Builds in public/ and vendor/v86/build/ have the same SHA256 `40908c8dede930609452d288e584206ff06941eb8c211e1ea0f1e893f7bb61ad`. No scheduler, clock, resolution or draw filtering changes.

### Environment

Fedora 43, kernel 7.3.6-100.fc43.x86_64, i5-1135G7, Chrome 159.0.8154.112 headless with Intel Vulkan ICD, Mesa 25.3.6-3. Active device reported WebGPU intel gen-12lp, isFallbackAdapter false. Guest has 1536 MiB RAM in 1614.2 MiB linear memory, 2 reported logical processors and one emulation worker. D3D9 replays on a separate worker. 1280×720, quality 2, AA 1, VSync 1. Original URL uses the symlink to driver-sf-full.wgb, ZIP64, 593 entries, 6,400,378,247 bytes, SHA256 `2ee0324c9db6410c51786e9bbbc6cc42f1ee8cb45bdeda2a6721d9fe08f29575`.

### Instrumented Story driving before SIMD

The 14.006 s run started at the freeway objective after the Bink repair, on battery. Separate instrumented windows overlap, so do not add these figures. Raw harness reports are under ignored `logs/driver/`. The game reported 75 frames, 5.35 FPS, mean 186.75 ms. The 75 present intervals in frameReport had p50 178 ms, p95 304 ms, max 409 ms and too few samples for a p99.

| Measurement | Result |
| --- | --- |
| Guest | 38.36 M instructions/frame at 205.4 M/s. perfStats last 60 frames averaged 162.9 ms v86, 21.13 ms thunks and 0.33 ms present. At this workload 30 FPS would require 1.15 billion instructions/s including API time. |
| Threads | T1 20.15 M, 96.59 ms/frame. T4 13.61 M, 70.74 ms. T3 2.78 M, 11.87 ms. T9 1.38 M, 5.69 ms. Thread slices include API work. |
| Scheduler and JIT | 7,796 scheduler ticks, 7,129 real switches over 76 presents. No separate switch duration measured. JIT enabled, no code invalidation ranges, tier 2 disabled. Worker CPU profile found 554/5,974 samples in cycle_internal and 414 in compiled g00bc7002. No evidence to justify changing scheduler quantum or memory safety checks. |
| Guest blocks | 7.04 s, 38 presents. Requested 0xbc6000 and 0xbc7000 in guestBlocks. These two pages account for 29.7% of guest instructions. Register upload 0xbc7002 ran 697,781 times, dirty check 0xbc7314 ran 2,855,222 times and exited at MOVMSKPS. Sampling at scheduler boundaries overweights calls and returns. |
| HLE | slowPathThunks and profilerStats found 92,208 CommitChanges (1,025 ms) and 12,154 BeginPass (600 ms). Separate perfThunks({top:25}) sample, 35 frames and 1,078 ms total, measured 12.79 and 8.38 ms/frame respectively. SetVector 2.73 and SetMatrix 2.14 ms/frame. |
| Renderer | renderBoundary counted 91,085 API draws in 76 presents, 1,198/frame. Its producer-side encoded field reads zero with split rendering. Render worker lifetime counters show 434,880 indexed draws submitted and encoded, 434,419 programmable pipeline hits vs 461 misses, 338,985 bind group hits vs 44,765 builds. Separate D3D9 capture has 1,254 draws. |
| Transfers | 742,775 commands, 78,963,759 bytes recorded, all replayed. 287,723 vertex and 260,151 pixel constant uploads, 2,011 index and 2,024 vertex unlocks. 165 textureReadbackForLock commands. One present fence per frame and no measured synchronous GPU round trips. No direct GPU timer or isolated shader compile durations. |
| Memory and I/O | 530.4 MiB dirty guest RAM, 466.8 MiB live guest allocations, peak 471.7 MiB. footprint saw 96.6 MiB buffers and 4.9 MiB textures on the emulator side. Render-worker GPU census was disarmed, so total VRAM and JS allocation rate are unknown. ioReport measured zero blocking guest reads in this window. This does not cover every streaming event. |

CPU emulation dominates. Even eliminating all API cost leaves considerably more than 33.3 ms of CPU work per frame. The shader comparison loop is only one part of that work. A 3 M iteration isolated mask and comparison loop took 449–582 ms warm with the old build and 153–206 ms with the new build, with identical masks. The browser benchmark below is the gameplay test.

### Earlier OpenCode uninstrumented 180-second run

BottleShip `19786fa` keeps full audio and adds the reproducible benchmark `tools/harness/perf/driver-sf.ts`. It ran from a fresh Chrome profile at the first city objective with one guest open. After a 30 s warmup the script held Up for 180 s in 18 ten-second windows, without profilers, traces, captures or GPU census, and read the renderer's cadence ring every 10 s. Raw files are under ignored `logs/driver/run-1797850368370/`.

| Run | Result |
| --- | --- |
| Frames | 1079 presents in 180.301 s; 4.89–6.89 FPS per 10 s window |
| Average | 5.98 FPS (complete ring; all presents direct `d3d9`) |
| Frame intervals | p50 158.4 ms; p95 291.9 ms; p99 350.5 ms; max 404.6 ms |
| Stalls | 827 of 1078 intervals >100 ms |
| End state | Car stopped at the wall near the 269 m remaining arrow; no crash or GPU device loss |

The post-run 4 s `threadWork` check (instrumented, not part of the timed 180 s) read 6.24 FPS and 48.52 M guest instructions/frame: T1 25.01 M / 87.6 ms, T4 13.04 M / 47.1 ms, T9 8.32 M / 17.4 ms, T3 8.9 k / 2.4 ms, T12 2.15 M / 5.6 ms, T2 0.7 k / 0.2 ms. Audio was active in the same window (`ring`/`master` peak 393/1000, `starvedBlocks` 0, no clip or limiter, DirectSound buffer playing).

**Bottleneck and missing 30 FPS targets.** Each city frame executes roughly 38–49 M guest instructions. At the measured v86 throughput of ~205–300 M instructions/s, 30 FPS would need ~1.15–1.45 billion guest instructions/s plus API time — about 4–5× the observed rate. Even if all API/thunk/renderer work vanished, guest CPU execution alone is several times the 33.3 ms budget. The limit is architectural: v86 runs the x86 game and its D3D9 submission code on one emulated CPU worker; the remaining costs and the fixes below do not change the order of magnitude. The required 30 FPS average, p95 <=33.3 ms, p99 <=50 ms and no recurring >100 ms stalls were all missed. Reaching them needs a different translation/execution architecture or direct recompilation of hot guest routines, not another safe configuration preset.

### Retained optimizations and measured effect

| Change | Measured effect |
| --- | --- |
| Direct city bitmap presentation + moving-model LOD (`79ed92f`) | 5.18 → 6.66 mean FPS in alternating 4.5 s samples (+28.5%; earlier reduced-mixing default) |
| D3D9 register-bank view reuse (`34a5b54`) | 100k alternating upload microbench 21.9–23.0 → 12.9–15.0 ms |
| D3DX aligned setter borrow (`49ddb16`) | 100k SetVector calls 104–160 → 37–60 ms |
| v86 SIMD MOVMSKPS/MOVMSKPD/PCMPEQD (`7e6d7a3`, `9d27466`) | Isolated 3 M mask/comparison loop 449–582 → 153–206 ms; full-frame gain not isolated |
| Mixer fallback poll 10→500 ms with original audio thresholds (`19786fa`) | Live A/B 4.74 → 6.24 FPS; T9 78.7 → 21.5 ms/frame; audible signal preserved |
| Linux NVIDIA→Intel adapter fallback (`e0bf5a0`) | Prevented the reported clean-boot device loss/crash; no FPS claim |
| Bink async frames, Orbit/WinHTTP ABI and CTAB bounds (`83dd799`) | Boot and intro-skip correctness; no FPS claim |

## Linux Chrome boot crash

BottleShip `e0bf5a0` fixes the reported crash on this Intel Gen12 / NVIDIA Turing laptop. Reproduced it in Google Chrome on Wayland using a temporary profile with default GPU selection. The initial NVIDIA device was lost importing a 720p image. Dawn reported an allocation of 3768320 bytes where 3932160 were required. The game saw CreateTexture return 0x8876086a during recovery and dereferenced a null texture at 0xbb0da7. The crash report ended at 0x8680.

On the original Driver URL in Linux Chromium, both the emulation and D3D9 workers now request the low-power adapter when the default vendor is NVIDIA. They switch only if that request returns Intel. Firefox keeps its default. No browser flags, system GPU changes or edits to the WGB are needed. Append `&driverGpu=default` to reproduce with the browser's original selection. Check for two "[Driver] Using Intel WebGPU" messages and no device loss on boot.

Click inside the game before entering Story to resume browser audio. In a clean Chrome profile on the original URL, select Story and New Game with Enter. Wait for the yellow loading icon to disappear and the dark intro image to appear. Two Enter presses a couple of seconds apart then reached the city after another loading screen. In the test, the menu appeared within ~35 s, the intro image within another 90 s and the first city objective ~35 s after skipping. Timing varies.

The profile used to reproduce the GPU crash later reached the menu on three launches but stayed on the black Story loading screen. An early Enter press and a separate hands-off test both stalled. Bink reported frame 5167/5167 on ch0_introduction_01.bik yet the game kept that handle open. In the successful clean run it closed automatically. The two profiles had identical offline.ini and graphics.ini contents. The failed profile also had an overlay-shadow.json and persisted registry. No causal link to those files was established. Keep the user's existing save folder and settings intact.

For a separate save on the same computer, run `bun run dev --host 127.0.0.1 --strictPort` from `driver-sf-web/bottleship` and use [Driver on 127.0.0.1](http://127.0.0.1:5174/?game=dev&load=/apps/external-wgb/driver-sf.wgb). Chrome keeps this origin's data separate from localhost. Keep using the same address to continue a save. The first attempt to retest the crashed profile on this origin was interrupted. A new isolated Chrome window on 127.0.0.1 reached the city with both workers on Intel and no device loss. This establishes a working fresh launch. It does not establish a repair of any stalled save.

## Windowed Chrome measurements

Latest retest on 127.0.0.1, Dec 21. Chrome reached the Story menu, closed the skipped intro handle, drove toward the first marker, braked and paused. Four 4.5 s samples during a 22 s Up hold were 5.33, 5.77, 5.33 and 3.10 FPS (mean 4.88). In the final sample T3 rose from ~3 to 95 ms/frame as its work increased to 11.76 M guest instructions. The laptop was on battery. See the local screenshot `driver-sf-web/driver-chrome-drive.png`. No WebGPU device loss occurred.

Tried `dbg.x87Locals(true)` in the isolated worker and verified the compiler emitted cached reads. Three stationary samples averaged 4.59 FPS. After restoring the default with `dbg.x87Locals(false)` and warming for 48 s, the next three averaged 5.77 FPS. Traffic and host clock speeds varied. There was no convincing improvement, so leave this off. The next useful profile is a T3 spike while crossing the first intersection.

In the clean profile, verified the objective to reach the freeway on-ramp, acceleration, braking and Escape to pause. See the ignored local screenshot `driver-sf-web/driver-chrome.png`. The first moving samples were 2.88, 3.11, 2.22 and 2.66 FPS, including substantial T2 and T3 work. Once the area settled and the test window had focus, four consecutive 4.5 s samples during a 24 s accelerator hold measured 5.98, 6.65, 6.00 and 6.21 FPS (mean 6.21). These are different parts of a drive, so the change cannot be attributed to focus alone. T1 and T4 still needed ~77–86 and ~61–67 ms per frame respectively. No sustained smooth frame rate. No full mission test. Interleaving retCacheHashMix on/off was inconclusive due to T2/T3 spikes. Left it at the default.

BottleShip `49ddb16` lets D3DX effect setters borrow aligned input until the synchronous setter has copied it into the effect. Packed arguments still use a copy. Six runs of 100,000 SetVector calls in the test browser took 104–160 ms before and 37–60 ms after. This measures setter cost alone. The regression test overwrites guest memory after setting aligned and unaligned vectors and checks that effect values are intact.

## Earlier performance comparison

BottleShip main commit `79ed92f` enables faster display and lower model detail for the Driver URL. Append `&driverPerf=0` to use the original compositor and model thresholds. The mixer-poll change is independent. Append `&driverPerf=0&driverAudio=full` to disable all three for comparison.

Chromium on Intel Vulkan, 1280×720, first city objective. Alternated old and new graphics settings in one boot with the earlier reduced-mixing default throughout. Each sample lasted 4.5 s. The car was coasting and traffic varied. This is a small comparison, not a sustained guarantee.

| Graphics | FPS samples | Mean FPS |
| --- | --- | ---: |
| Previous | 4.66, 5.55, 5.32 | 5.18 |
| New | 6.88, 6.21, 6.88 | 6.66 |

Mean gain was 28.5%. Separate acceleration samples were 5.55 and 6.00 FPS. Verified 31 image transfers in 4.5 seconds on the page, 6.87 FPS versus 6.88 from guest presents. The direct page output also returned correctly after Escape → pause → Escape. The ignored local screenshot is `driver-sf-web/driver-city.png`.

- The split render worker already produces an opaque ImageBitmap. On frames with at least 500 draws and no active video or GDI overlay, pass that bitmap to a page bitmaprenderer. The main canvas keeps input and layout. The previous worker import and composite took ~21 ms/frame, the transfer ~0.16 ms in the prototype. This is a worker-side timing only. The fast path skips BottleShip post-processing and the usual canvas mirror. Use `driverPerf=0` when diagnosing effects, captures or overlays. The normal compositor still handles video, menus with low draw counts, overlays and unsupported browsers.
- Driver's SetLODThreshold at VA 0x645530 and the selection code at 0x6a5010 led to the moving model table. The helper in `src/worker/core/hooks/driver-sf.ts` checks original code, bounds and the entire affected threshold profile, then multiplies projected-size cutoffs by 8 once. Moving models switch to less detailed versions sooner. Static detail and large changes to the first two tables gave no reliable gain. No executable on disk was changed.
- Rejected v86 block chaining after a live test fell to ~2.9 FPS following the cache clear. The earlier `SetDrawDistance` lead controls icons. Keeping that knob unchanged.

## Alternative browser engines

The most relevant independent comparison is [Boxedwine 26R2](https://github.com/danoon2/Boxedwine/blob/77217e4cbc1bc463a770fe2ab8cb96dc84e5d1bc/README.md). It has a multithreaded Wasm JIT and Wine Direct3D through 9.0c in browser builds. The older notes about a fixed-function-only bridge do not establish a limit for this release. There is no measured Driver FPS for it here. It still emulates x86.

Inspected release/26R2 at 77217e4. Its [browser shell](https://github.com/danoon2/Boxedwine/blob/77217e4cbc1bc463a770fe2ab8cb96dc84e5d1bc/project/emscripten/boxedwine-shell.js#L3168-L3229) fetches an app ZIP as an ArrayBuffer and reads the directory offset as a 32-bit number. Checked this WGB. The 32-bit field is 4294967295, which has no directory signature. ZIP64 locates the actual directory at 6400321725. Of 593 entries, 194 start above the 32-bit limit. The [browser build](https://github.com/danoon2/Boxedwine/blob/77217e4cbc1bc463a770fe2ab8cb96dc84e5d1bc/project/emscripten/buildInstructions.md) also caps the Wasm heap at 3 GiB. The archive size and guest heap are separate constraints.

The subsequent trial uses the full ZIP64 index directly. For a fresh setup from `driver-sf-web` run the following. The first three commands need network access. On Fedora the Wine build uses dnf download, rpmkeys and cpio to unpack local cross-compiler packages when i686-w64-mingw32-gcc is missing. Builds and downloads stay under ignored `boxedwine/runtime/`. The existing full bundle is required.

```sh
python3 boxedwine/setup.py
bash boxedwine/build.sh
bash boxedwine/compile_wine.sh
python3 -m unittest discover -s boxedwine
python3 boxedwine/server.py
```

Open [the alternate launcher](http://127.0.0.1:5191/). Add `?debugWine=1` for Wine exception and module tracing. The server selects the local build on startup when present. Pass `--stock` for the upstream release. Check the engine path printed by the server. The two local tests passed for ZIP64 offsets above 4 GiB, BOM reads, out-of-range requests, wrong hosts and invalid paths. For a future driving comparison, use `await driverBenchmark(180)` in the tab after reaching Story. It counts WebGL canvas transfers and records intervals in milliseconds. Verify actual car motion separately. Avoid switching defaults until this beats the baseline.

The native Linux bridge runs the original i386 code directly. A browser-only approach still needs translation of those instructions. A longer-term option is to retain the working Win32/WebGPU paths and recompile the hottest game routines into WebAssembly in batches. Validate guest outputs and full-frame timings. T1 and T4 still share a CPU, so saving a few milliseconds on individual uploads cannot deliver 30 FPS on its own.

## Run and rebuild

The installation root is the parent repository (master, remote origin). The nested BottleShip checkout is a separate repository (main, remote fork). Baseline commits before this session were dc9644a and e84a540 respectively. Check both working trees. The full ZIP64 archive is 6,400,378,247 bytes. The older 3.9 GB input lacks Install and Locale. Keep the original for the manifest and registry used by build-driver.py. Never commit either bundle, saves or game binaries.

From driver-sf-web/bottleship run `bun run dev` and open [Driver](http://localhost:5174/?game=dev&load=/apps/external-wgb/driver-sf.wgb). The dev client translates this path to Vite's Range endpoint. The public symlink resolves to driver-sf-full.wgb. The build uses -offline, the supplied INIs in My Documents, skipVideo, and separate browser storage for saves. See README.md for rebuilding. The game reports two logical CPUs but guest threads share a single v86 CPU.

The boot fixes include D3DXCreateTexture, walking past long DBUG shader comments to CTAB, and DirectSound8 COM activation. Story → New Game takes two Enter presses from a fresh profile. Use a WebGPU browser. The Intel Vulkan ICD worked in headless Google Chrome here. Test a new profile to avoid overwriting progress.

## Audio and performance

The default URL preserves Driver's original audio levels. BottleShip `19786fa` keeps the original volume thresholds at 0xfdd418 and 0xfdd41c (0.001 and −60 dB) and only extends the Wwise mixer's idle fallback poll at 0xfdd56c from 10 to 500 ms. Append `&driverAudio=full` to restore the original 10 ms fallback for comparison. No installed executable, packaged content or saved settings are changed.

In BottleShip, `src/worker/core/hooks/driver-sf.ts` installs only for `app:driver-san-francisco`. On the first matching wait in the Wwise mixer it verifies the wait-loop instructions and the 10 ms timeout, then writes the timeout once. The existing wait still wakes on its event and finishes normally; executable bytes, stack state and audio thresholds are untouched. No thread suspension or instruction replacement. Tests live in `tools/tests/driver-sf-audio.test.ts`.

Live same-scene A/B on the Intel GPU at 1280×720 (Up held, `audioSignal` reset, single 4 s samples; traffic varies). `poll` is the fallback wait timeout; `thresholds` are the original volume floor pair.

| Configuration | FPS | Guest insns/frame | T9 ms/frame | Ring peak /1000 |
| --- | ---: | ---: | ---: | ---: |
| Original: poll 10 ms, 0.001 / −60 dB | 4.74 | 74.6 M | 78.7 | 434 |
| poll 100 ms, original thresholds | 6.24 | 52.5 M | 28.5 | 471 |
| Default: poll 500 ms, original thresholds | 6.24 | 49.2 M | 21.5 | 512 |
| Earlier default: poll 500 ms, 1 / 0 dB | 6.74 | 44.4 M | 10.1 | 3 (silenced) |

The earlier reduced-mixing default changed both thresholds and silenced the game (ring/master peak 3/1000, DirectSound buffer peak 0.001 instead of 0.25–0.51). `19786fa` removes both threshold writes. Poll-only preserves audible output (ring/master peak ~0.39–0.51, `starvedBlocks` 0) and cuts T9 mixer CPU about 3.7× versus the original 10 ms poll. Earlier Dec 20 threshold-changing samples from `023d966` are historical: original 3.14 FPS / 88.4 M instructions / 137.6 ms mixer; reduced 4.55 FPS / 43.9 M / 13.9 ms; reloaded city 4.56 FPS / 37.9 M / 6.7 ms; accelerating samples 4.28–4.57 FPS. A Dec 20 drive that held Up for 118 s with steering inputs sampled 4.28, 4.28, 4.85, 5.12 and 4.27 FPS, with a bridge drop to 2.26 FPS as T3 reached 14.3 M instructions / 158 ms per frame. Those earlier samples used the silenced thresholds and are not current-default measurements.

## Reproduce the measurements

From the dev player console in the city, wait until the objective is visible. Measure each configuration several times while stationary. Loading, menus and cinematics have different workloads. The heartbeat can show 0 despite real presents. The following reads the emulator's actual frame count.

```js
const h = window.__BS__.harness
async function measure() {
  const r = await h.rpc("threadWork", [{ms: 5000}])
  console.log({fps: 1000 * r.frames / r.elapsedMs, instructionsPerFrame: r.totalInsnsPerFrame})
  console.table(r.threads.map(({id, insnsPerFrame, cpuMsPerFrame}) =>
    ({id, insnsPerFrame, cpuMsPerFrame})))
}
await measure()
```

For the reproducible final benchmark, use a fresh profile at the first city objective with only that tab open. From `driver-sf-web/bottleship`:

```sh
BS_CDP_PORT=<Chrome debug port> bun tools/harness/perf/driver-sf.ts
```

It waits 30 s, holds Up across 18 ten-second windows (180 s), writes the cadence summary to `logs/driver/run-<timestamp>/result.json`, and exits non-zero if the cadence ring is incomplete. Use `--profile` only in a separate instrumented session.

To test input, run `await h.rpc("keyHold", [38, 6000])` and observe the distance and scenery. This holds Up asynchronously. Do not overlap holds on the same key. The first timer releases the key even when the second hold has time left. Use 37 for Left, 39 for Right, 40 for brake and 13 for Enter. Keep the test profile separate from real saves.

## Experiments and next steps

- Thread numbers are session-specific. In this run T9 mixed audio. T4 submits D3D9 frames and suspending it stalls the game. T1 handled game work. Profiling by the closest exported symbol wrongly attributed much of T1 and T4 to Wwise. Add 0x400000 to Driver.exe RVAs for this build.
- Returning failure from Wwise Init at 0xc54c70 crashed before the menu. Keep initialization, callbacks and the event loop intact. The earlier OpenCode experiments with JIT tier 2 and fastmemWrites also regressed.
- Live JS versions of the guest shader register upload and dirty check at 0xbc6fa0 and 0xbc72d0 reduced T4 guest instructions from ~15 M to ~5 M. The JS overhead largely offset that saving. A separate trial dispatching D3DX effect BeginPass, CommitChanges, EndPass and End through JS fast paths slowed the scene from 4.6–4.8 to 3.1–3.4 FPS. Neither experiment is installed.
- While driving, T1 alone took 106–112 ms/frame and T4 took 93–98 ms/frame on the same CPU. Further audio work has limited upside. Profile guest math, draw submission and effect parameter packing separately. Use the worker CPU profiler and per-thread counters together. Validate changes with traffic and steering visible.
- Tried an 800×450, low-quality test overlay. Driver selected 800×600. A dev server restart interrupted the trial and a subsequent attempt remained on Loading. No valid low-resolution city comparison. Restored the isolated profile to 1280×720, quality 2, AA 1, VSync 1. The packaged INIs were never changed.

## Changes and checks

BottleShip main includes `023d966` for the original reduced-mixing experiment (its threshold writes are superseded by `19786fa`, which preserves full audio and keeps only the 500 ms mixer poll), `34a5b54` for D3D9 constant uploads and `19786fa` for the audio fix plus `tools/harness/perf/driver-sf.ts`. The D3D9 upload change uses the persistent hardware, software vertex processing and pixel register views. A browser microbenchmark of 100,000 alternating four-float vertex and pixel updates used 21.9–23.0 ms before and 12.9–15.0 ms after, following warm-up. This only measures the upload methods. The isolated device fixture uses the same register bank sizes as the game.

From `driver-sf-web/bottleship` these passed locally (1,547 passed, 26 skipped, 0 failed in 170 files; typecheck exited 0).

```sh
GOMAXPROCS=2 GOMEMLIMIT=1200MiB bun run typecheck
bun test tools/tests/driver-sf-*.test.ts tools/tests/child-session.test.ts tools/tests/ctab-parser.test.ts tools/tests/d3d9-*.test.ts tools/tests/d3dx9-*.test.ts tools/tests/dsound-*.test.ts tools/tests/kernel32-vista-threading.test.ts tools/tests/wgb-cache-policy.test.ts
```
