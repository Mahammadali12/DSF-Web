# Measurement log

Local machine on 2026-12-22. Intel Core i5-1135G7, 4 cores / 8 logical CPUs, 15 GiB available RAM class, Iris Xe Gen12LP, Fedora 43, Mesa 25.3.6-3.fc43 Vulkan, Chrome 159.0.8154.112. Chrome reported WebGPU intel / gen-12lp. Browser runs used the Intel Vulkan ICD, Vulkan feature and ANGLE Vulkan.

| Path | Result | Scope |
| --- | --- | --- |
| BottleShip | best previously recorded 5.98 FPS, later 5.14 and 5.35 | Earlier Story city runs. See ../driver-sf-web/PLAN.md. |
| Boxedwine | 71 city frames in about 97 s before failure | Previous drive attempt, p95 1698.1 ms and max 2133.8 ms for completed intervals, 83.4 s stall. No successful benchmark. |
| Independent Wasm | 4.10 FPS | Short driving sample during the first Story objective, 6b82e49. See below. |

No new native run was used as a performance baseline. Old experiments did not follow a shared five-minute protocol.

## Isolated real code

Run make compare with the local reference checkout available. tests/compare.mjs checks output memory in both engines and records the local v86 Wasm identity. Node 24.22.3, 2,000 invocations of 0xbc72d0 with 127 clean records per timed sample. Seven alternating warm samples. In an initial run generic translation took 36.14 ms versus 13.78 ms with the existing JIT. With the guarded SIMD loop the later median was 1.504 ms versus 15.238 ms, a 10.13× ratio on this one workload. This fixture favors the fast path. It excludes game scheduling, changing registers, draws and presentation. Do not extrapolate FPS.

## Gameplay gate still open

Keep a local save hash, fixed Free Drive spawn, camera, input trace and settings. Warm shaders and assets before starting 300 seconds of active driving at 960×540. Count distinct completed game presents only. Retain timestamps including gaps and compare successive minute windows, p95 ≤33.3 ms, p99 ≤50 ms, mean ≥30 FPS and no recurring >100 ms stalls. Repeat at 1280×720 only after passing. Check Story separately and compare visual and physics evidence.

Existing counters measure inclusive Wasm slices, service body time and elapsed asset reads. No isolated memory, scheduler, command production, GPU execution, audio, or game present counters yet. GPU submission time alone cannot measure GPU execution.

## December 24 startup checkpoints

Two isolated Chrome runs on Intel Vulkan completed 12 WebGPU video submissions each. The warm run had 106 OPFS hits and fetched zero game asset bytes over HTTP. That excludes Wasm, metadata and scripts. At this stop the guest had executed about 30 million blocks and switched among nine guest threads. DirectSound buffer writes and WebGPU queue completions are diagnostic counters.

An idle discovery run in Node stopped at its budget with 1,792,457,015 guest blocks, 7,542,985 API calls, 163,293 switches, 3,243 movie decodes and two movie opens. Inclusive slices measured about 65.9 s in Wasm and 49.5 s in services, including 39.1 s decoding. This excludes build and incremental linking. This is startup and looping video only. No gameplay samples exist.

## December 25 checks

The first long Chrome trace from the handoff stopped at 0x76b186 with 128,419 skipped calls among 150,900 draw requests. After expanding the shader translator, Chrome reported zero skips at a 90,000-draw startup checkpoint, with 105 programs. This includes loading and hidden scene work. Direct canvas compositing failed visibly in this profile. A subsequent run using the local RGBA pool displayed the intro and loading screens. Measuring actual presentation remains necessary.

The offline 2.6-billion-operation discovery run reached the budget with 2,589,086,230 blocks and 337,673 draw calls. It includes movies and no GPU. Its guest presents are unsuitable for estimating driving FPS. Use the browser to validate those scenes.

## December 26 loop tests

Single-process Node test, alternating the previous Dec 25 module and the first grouped build. Medians of seven warm timings with the same input and block budget. `DSF_BASELINE=build/baseline node tests/regions.mjs` uses the ignored local snapshot.

| Guest VA | Work per sample | Previous | Grouped | Ratio |
| --- | ---: | ---: | ---: | ---: |
| 0x6bc800 | 2,621,440 blocks | 54.91 ms | 22.66 ms | 2.42× |
| 0xbc2221 | 2,720,000 blocks | 53.89 ms | 50.44 ms | 1.07× |

These loop measurements exclude graphics and Windows calls. The browser now records timestamps and sparse pixel fingerprints at canvas uploads for scene candidates outside movies after the third movie closes. build/scene-samples.json is overwritten by the navigation test. A scene candidate can still include an overlay or loading screen. Inspect consecutive screenshots before choosing measurement windows. The direct canvas switch does not provide this instrumentation.

## December 26 first measured drive

In isolated Chrome the first grouped build passed 0xb4cc34. Escape and Enter advanced to Story. ArrowUp was held from block 1,243,255,901. Checkpoints 11–16 show the player car on the freeway approach. The window ends before the next movie. Running `node tests/measure.mjs 11 16 build/first-drive` counted 180 different sparse image fingerprints in 43.615 s. The 179 completed intervals averaged 4.104 updates/s, p95 381.195 ms, p99 417.670 ms, max 454.510 ms, 178 over 100 ms. This is a short sample of Canvas2D writes after WebGPU readback. It does not certify compositor presentation or a five-minute run.

Endpoint differences per interval are approximate because progress snapshots arrive about every 100 ms. They give 4.19 million translated blocks (187.0 ms), 17,012 API calls (36.4 ms), and 1,406 draw requests. Main, two job threads and render thread contributed about 1.83, 0.77, 0.52 and 1.03 million blocks respectively. Sampling those threads in an offline run identified vector operations at 0x4085d0 and 0x417500 and parameter processing around 0xbc6ef0, 0xbc7430 and 0xbc2221. There is no evidence that all those cycles are idle waits.

The first run later ended on an untranslated switch at 0x439321. This motivated offline switch recovery. Run `DSF_LOW_DETAIL=1 node tests/navigate.mjs` for the optional reduced moving-model profile. The browser test requires the isolated Chrome profile on port 9232. Save each run separately before repeating.

### Switch and status tests

On 87d2754 the next 180 distinct frames over checkpoints 11–16 took 42.31 seconds (4.23 FPS, p95 353.2 ms). The guest requested a 1280×720 backbuffer. Passing lowDetail did not apply the moving-model change. The first expected threshold 0.026697 was 0.26697 in this environment. The 0x5fba50 script callback subsequently ended that run at 2,536,478,793 blocks.

With direct compare branches, dead flag removal, and the larger branch radius, DSF_BASELINE=build/switches node tests/regions.mjs gave 23.49 → 22.93 ms on 0x6bc800 and 40.94 → 18.02 ms on 0xbc2221. The second loop now executes inside a region. Neither result measures a game frame.

The next Chrome run used 960×540 color and depth targets for the 720p display, confirmed by gpu.worldSize. Between checkpoints 11 and 16, 182 distinct samples took 40.875 s. This is 4.43 FPS, p95 333.87 ms and p99 434.22 ms. Wasm time per interval was about 169.6 ms and API time 36.0 ms. Every interval still exceeded 100 ms. The scene is visibly grainy and overexposed.

After checkpoint 16, node tests/sample-worker.mjs collected 20,697 CPU samples from the disposable Chrome game worker over 12 seconds including the transition to movie 4. The central Wasm dispatcher had 2,961 direct samples and JS execute had 2,542. The single most common named guest block had 381. This profile includes profiler overhead, and the samples must not be read as exact frame times. It points to the costs shared by many blocks and Windows calls.

## Direct calls and the 540p drive

Using the direct-call build with another guest test active gave 4.33 FPS for the early driving window. The repeat below ran after the other process finished. The two runs are unsuitable for isolating a compiler speed ratio. The Node test itself executed 5,966,927,608 guest blocks but stayed in movie 2.

`DSF_STEER=1 node tests/navigate.mjs` on the isolated Chrome profile, 960×540 world target. From block 1,450,010,334 to 2,201,360,822, 181 distinct sampled images took 39.212 s. The 180 intervals gave 4.590 FPS, p95 323.91 ms, p99 382.05 ms, max 390.82 ms. All 180 intervals exceeded 100 ms. Roughly 164.8 ms per interval went to Wasm and 33.8 ms to host APIs, with 4.17 million guest blocks, 16,942 host calls and 1,396 draws. The frame counts exclude movie and startup traffic. This is a short sample before the scheduled steering pulses, after which the game may take a different route. No five-minute claim.

## December 26 page-check and fuel changes

The page-permission check now loads the end-page byte conditionally (only when the access might cross a page boundary), and `e.run` fuel rose from 10,000 to 100,000 blocks per JS/Wasm transition. A stack fast path was attempted but fails Wasm validation in fused regions.

A Chrome navigation run on the resulting build (driver.wasm 163 MB main module plus 21 cold modules) reached Story and held ArrowUp from about block 1.25 billion. Between checkpoints 10 and 16, 181 distinct samples over 75 s gave about 7 FPS world presents. Per interval: roughly 4.1 million guest blocks, 17,000 host calls, 1,400 draws. Wasm dominated at about 160 ms per interval versus 34 ms of API time. All intervals still exceeded 100 ms; the 30 FPS gate (≤33.3 ms per frame) remains open.

The block-level microbenchmark on 0x6bc800 measured about 15.8 ns per block. Real-world mixed guest code measures about 25 ns per block including dispatch, permission checks and register save/restore. Block fusion already groups about 65% of blocks into regions, but dynamic calls and returns still go through the table dispatcher.

Remaining gaps to 30 FPS: per-block `call_indirect` dispatch, page-permission loads on every memory access, and global register save/restore at every block boundary. Each is addressable but none alone reaches the required ~4-6× speedup.
