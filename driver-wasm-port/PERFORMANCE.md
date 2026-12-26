# Measurement log

Local machine on 2026-12-22. Intel Core i5-1135G7, 4 cores / 8 logical CPUs, 15 GiB available RAM class, Iris Xe Gen12LP, Fedora 43, Mesa 25.3.6-3.fc43 Vulkan, Chrome 159.0.8154.112. Chrome reported WebGPU intel / gen-12lp. Browser runs used the Intel Vulkan ICD, Vulkan feature and ANGLE Vulkan.

| Path | Result | Scope |
| --- | --- | --- |
| BottleShip | best previously recorded 5.98 FPS, later 5.14 and 5.35 | Earlier Story city runs. See ../driver-sf-web/PLAN.md. |
| Boxedwine | 71 city frames in about 97 s before failure | Previous drive attempt, p95 1698.1 ms and max 2133.8 ms for completed intervals, 83.4 s stall. No successful benchmark. |
| Independent Wasm | zero gameplay frames | Startup only. No FPS, p95 or p99 estimate. |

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
