# Driver San Francisco browser handoff

Updated 2026-12-21. Keep this file current after each verified change. The goal is playable offline Story missions, entirely client-side. Leave the separate native-port bridge alone.

## Current state

The browser boots into Story and accepts acceleration, steering, braking, reversing, pause/resume and camera changes. In the Dec 20 run the car crossed the bridge, cleared the first yellow route marker and drove up the freeway ramp. The ramp marker disappeared. No mission-complete screen or next objective was verified. The Dec 21 speed build retested city driving and pause/resume in a fresh test profile. It remains too slow for comfortable driving. Do not count this as a completed mission.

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

BottleShip main commit `79ed92f` enables faster display and lower model detail for the Driver URL. Append `&driverPerf=0` to use the original compositor and model thresholds. The previous audio optimization is independent. Append `&driverPerf=0&driverAudio=full` to disable both optimizations.

Chromium on Intel Vulkan, 1280×720, first city objective. Alternated old and new graphics settings in one boot with reduced mixing throughout. Each sample lasted 4.5 s. The car was coasting and traffic varied. This is a small comparison, not a sustained guarantee.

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

For an isolated trial use multiThreadedJit with matching Wine 11, a small app ZIP and a read-only, range-backed mount for the large assets. Keep writes in a separate test overlay. Verify Shader Model 3, D3DX effects and the first objective before comparing the same route. No Boxedwine build, Wine files or alternate port were installed in either repo. Emscripten was absent here. Avoid switching until a trial beats the measured baseline.

The native Linux bridge runs the original i386 code directly. A browser-only approach still needs translation of those instructions. A longer-term option is to retain the working Win32/WebGPU paths and recompile the hottest game routines into WebAssembly in batches. Validate guest outputs and full-frame timings. T1 and T4 still share a CPU, so saving a few milliseconds on individual uploads cannot deliver 30 FPS on its own.

## Run and rebuild

The installation root is the parent repository (master, remote origin). The nested BottleShip checkout is a separate repository (main, remote fork). Baseline commits before this session were dc9644a and e84a540 respectively. Check both working trees. The full ZIP64 archive is 6,400,378,247 bytes. The older 3.9 GB input lacks Install and Locale. Keep the original for the manifest and registry used by build-driver.py. Never commit either bundle, saves or game binaries.

From driver-sf-web/bottleship run `bun run dev` and open [Driver](http://localhost:5174/?game=dev&load=/apps/external-wgb/driver-sf.wgb). The dev client translates this path to Vite's Range endpoint. The public symlink resolves to driver-sf-full.wgb. The build uses -offline, the supplied INIs in My Documents, skipVideo, and separate browser storage for saves. See README.md for rebuilding. The game reports two logical CPUs but guest threads share a single v86 CPU.

The boot fixes include D3DXCreateTexture, walking past long DBUG shader comments to CTAB, and DirectSound8 COM activation. Story → New Game takes two Enter presses from a fresh profile. Use a WebGPU browser. The Intel Vulkan ICD worked in headless Google Chrome here. Test a new profile to avoid overwriting progress.

## Audio and performance

The default URL enables reduced mixing. Append `&driverAudio=full` and reload for the original audio settings. Reduced mixing can silence dialogue, engine sounds and music. It is a performance tradeoff. No change to the installed executable, packaged content or saved settings is required.

In BottleShip, `src/worker/core/hooks/driver-sf.ts` installs only for `app:driver-san-francisco`. On the first matching wait in the Wwise mixer it verifies two code signatures and the three original data values, then updates those values once. At VA 0xc7a0bc the mixer reads its fallback timeout from 0xfdd56c (10 → 500 ms). It still wakes on its event. The volume threshold pair at 0xfdd418 and 0xfdd41c goes from 0.001 and −60 dB to 1 and 0 dB. The existing wait finishes normally. No thread suspension or instruction replacement. Tests live in `tools/tests/driver-sf-audio.test.ts`.

Measurements on the Intel GPU at 1280×720. Short city samples vary with traffic, shader compilation and camera. The first two rows were measured by changing live settings in the same stationary scene.

| Run | FPS | Guest instructions/frame | Mixer ms/frame |
| --- | ---: | ---: | ---: |
| Original values | 3.14 | 88.4 M | 137.6 |
| Reduced mixing | 4.55 | 43.9 M | 13.9 |
| Reload with code change, city | 4.56 | 37.9 M | 6.7 |
| Accelerating, two samples | 4.28–4.57 | 41.9–42.9 M | 5.7–6.5 |

Dec 20 build at 1280×720 reached the city again (4.57 FPS as traffic entered). With Up held for 118 seconds and short steering inputs, the first five 3.5 s samples were 4.28, 4.28, 4.85, 5.12 and 4.27 FPS. A sixth sample near the bridge dropped to 2.26 FPS. T3 spiked to 14.3 M instructions and 158 ms/frame in that sample. Investigate T3 during streaming or collisions before attributing those drops to the mixer. Short samples give no clear evidence of a separate city FPS gain from the D3D9 change.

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

To test input, run `await h.rpc("keyHold", [38, 6000])` and observe the distance and scenery. This holds Up asynchronously. Do not overlap holds on the same key. The first timer releases the key even when the second hold has time left. Use 37 for Left, 39 for Right, 40 for brake and 13 for Enter. Keep the test profile separate from real saves.

## Experiments and next steps

- Thread numbers are session-specific. In this run T9 mixed audio. T4 submits D3D9 frames and suspending it stalls the game. T1 handled game work. Profiling by the closest exported symbol wrongly attributed much of T1 and T4 to Wwise. Add 0x400000 to Driver.exe RVAs for this build.
- Returning failure from Wwise Init at 0xc54c70 crashed before the menu. Keep initialization, callbacks and the event loop intact. The earlier OpenCode experiments with JIT tier 2 and fastmemWrites also regressed.
- Live JS versions of the guest shader register upload and dirty check at 0xbc6fa0 and 0xbc72d0 reduced T4 guest instructions from ~15 M to ~5 M. The JS overhead largely offset that saving. A separate trial dispatching D3DX effect BeginPass, CommitChanges, EndPass and End through JS fast paths slowed the scene from 4.6–4.8 to 3.1–3.4 FPS. Neither experiment is installed.
- While driving, T1 alone took 106–112 ms/frame and T4 took 93–98 ms/frame on the same CPU. Further audio work has limited upside. Profile guest math, draw submission and effect parameter packing separately. Use the worker CPU profiler and per-thread counters together. Validate changes with traffic and steering visible.
- Tried an 800×450, low-quality test overlay. Driver selected 800×600. A dev server restart interrupted the trial and a subsequent attempt remained on Loading. No valid low-resolution city comparison. Restored the isolated profile to 1280×720, quality 2, AA 1, VSync 1. The packaged INIs were never changed.

## Changes and checks

BottleShip main includes `023d966` for reduced mixing and `34a5b54` for D3D9 constant uploads. The second change uses the persistent hardware, software vertex processing and pixel register views. A browser microbenchmark of 100,000 alternating four-float vertex and pixel updates used 21.9–23.0 ms before and 12.9–15.0 ms after, following warm-up. This only measures the upload methods. The isolated device fixture uses the same register bank sizes as the game.

From `driver-sf-web/bottleship` these passed locally (1,543 passed, 26 skipped, 0 failed in 169 files).

```sh
GOMAXPROCS=2 GOMEMLIMIT=1200MiB bun run typecheck
bun test tools/tests/driver-sf-*.test.ts tools/tests/child-session.test.ts tools/tests/ctab-parser.test.ts tools/tests/d3d9-*.test.ts tools/tests/d3dx9-*.test.ts tools/tests/dsound-*.test.ts tools/tests/kernel32-vista-threading.test.ts tools/tests/wgb-cache-policy.test.ts
```
