# Running the translated browser build

Use the project root containing your local game files. Keep this server on loopback. It supplies static files and byte ranges. Guest code, rendering, audio and profile writes run in Chrome.

```sh
python3 driver-wasm-port/x86/serve.py --port 5193
```

Open [the game](http://127.0.0.1:5193/) in Chrome with hardware acceleration. Click the canvas or press a key to start Web Audio. Use the arrow keys and Enter in the menus, Escape to back out and double-click for fullscreen. Try [the FPS counter](http://127.0.0.1:5193/?fps), [lower model detail](http://127.0.0.1:5193/?lowDetail&fps), or [mute](http://127.0.0.1:5193/?DSF_MUTE=1). Keep the same browser profile, host and port to retain the local IndexedDB save. A different origin has a separate save. No host save is imported or replaced.

## Rebuild

The build uses the local PE, the existing offline compiler in driver-wasm-port, the reference checkout in ~/standalone-pe-wasm, their Python environments, Node and Emscripten. Use the pinned PE and manifest. Run these from the project root if generated files are absent.

```sh
make -C driver-wasm-port setup inventory
driver-wasm-port/renderer/build.sh
driver-wasm-port/renderer/build-movies.sh
driver-wasm-port/x86/build.sh
```

The main module uses offline x86 to WebAssembly text translation with statically linked branches, plus cold Wasm modules. The C lifter compiles 1,200 integer regions including the PE entry with Emscripten and installs their exports in the same dispatch table. C also handles repeated shader lookups and uploads. The remaining code still uses the original offline translator. The guest scheduler switches register contexts cooperatively. The build uses neither an emulator nor a native game process.

The tuning pass uses addresses sampled by Chrome. It checks the exact original body and runtime helpers before replacing a function. It checks permissions once per bounded span based on an incoming register, then keeps frequently used registers in Wasm locals. If the range cannot be proved safe, execution takes the original checked path. Add `?baseline` to compare the pre-tuning main module.

The tuned image also uses a table with one byte per 4 KiB page across the 32-bit address space. The low two bits give the current page's read and write permissions. The next two give the permissions shared by this page and its successor. The runtime updates the table whenever protection changes. Accesses up to 16 bytes can take the fast path when both pages allow them. Otherwise the generated code checks whether the operand fits on the current page and retains the original fault exit. Entries above the 1 GiB guest ceiling stay zero. From driver-wasm-port, run `.venv/bin/python -B tests/access.py && node tests/access.mjs` to check both leaf and grouped translations against an independent bounds and permission model.

At 0xbc6ef0 and 0xbc6ff0 the linker retains the original table functions for fallback. The C loops check guest memory permissions, aliasing and the remaining block budget before retiring each iteration. They return to the ordinary translation on a hash collision or an incomplete iteration. The progress counters `lookupBlocks` and `uploadBlocks` record blocks completed by the lookup and SIMD upload loops. The baseline query disables both. From driver-wasm-port, run `node tests/shader.mjs` to compare the two paths. When build/cases.json is present, `DSF_LINKED=1 node tests/diff.mjs` also checks the linked image against the saved CPU reference cases.

The upload prologue at 0xbc6fa0 takes a direct jump into the loop. The tuned function sends that jump through the linked table once. A fallback enters with the instruction pointer already set to the loop address. The shader tests cover both entry routes and compare registers, memory, fault sites and remaining execution budgets.

The vector wrapper at 0x40a480, its call to 0x4085d0 and its return at 0x40a4cc can retire together in C. The entry checks the input and stack ranges and requires a budget of at least three blocks. The original translations handle aliases, partial calls and faults. The `clearBlocks` counter includes all three blocks per completed call.

The main page transfers its canvas to a dedicated WebGL2 worker. The x86 worker serializes commands using the bridge.h layout. It publishes chunks through two shared 64 MiB slots. The renderer releases each slot after copying it. Keyboard and mouse events return through a shared queue. The native socket launcher remains independent. Bink playback uses the local FFmpeg Wasm build. The browser runs the existing offline command line.

## Reproduce local checks

```sh
mkdir -p .bench/bn
python3 driver-wasm-port/x86/serve.py --test entry --port 0
python3 driver-wasm-port/x86/serve.py --test menu --port 0 --out .bench/bn/menu
python3 driver-wasm-port/x86/serve.py --test drive --port 0 --timeout 480 --out .bench/bn/drive > .bench/bn/drive.log
```

Each test opens a disposable Chrome profile. Only the test server accepts screenshots and measurement receipts. On a hybrid laptop select the intended GPU before launch and verify the renderer receipt. Check the PNGs for the highlighted menu selection and visible gameplay. The short drive probes Story, holds the accelerator and collects 120 high-draw frames. It compares the game-written autosave hash after a page reload, then restarts Chrome with the same temporary profile and checks it again. The probe does not certify five minutes, continuous movement, Free Drive or 30 FPS. A slow run may need a longer timeout.

Use `--test cinematic --timeout 600` for the strict check that the Story script plays the entire introduction file before closing it. The game can pause the movie to show an in-engine sequence and close it while paused. In that case the strict test fails. Use `--test story --timeout 600` to follow the transition and record another 120 frames with more than 1,000 draws. Its `storyTransition` and `finished` events report `fullMovie` separately. Both tests play the first logo and skip the menu clip. Review frames before drawing conclusions about player control.

The FFmpeg audio decoder reads up to 1.2 seconds ahead of the video decoder using a second cursor over the same local bytes. Both use the video packet boundaries. On pause and close the worklet trims future audio. On resume the worker resends the unconsumed packets. Inspect `movieUnderruns` and audio peaks in live logs. The DirectSound reports separately include the peak mixed sample and the number of bytes read from the game sound package.

Run these from the project root for deterministic decoder tests. The last command drives the complete intro file through the movie API without real-time pacing or game scripting.

```sh
node driver-wasm-port/tests/audio.mjs
node driver-wasm-port/tests/movie-audio.mjs
node driver-wasm-port/tests/story-file.mjs
```

Use `python3 driver-wasm-port/x86/report.py .bench/bn/movie6.log` to review the recorded Story transition. The independent `storyFileComplete` field requires every frame in order. A completed transition alone leaves this field false.

## Free Drive and timing

The disposable Free Drive origin uses the same progression selection as tools/free-drive.py and reads a copy of the existing 19,704-byte local player checkpoint. No test data is written back to the installed profile. The test records its seed hash, camera selection, frame timings and screenshots. Keep one run per directory and place the log alongside it with the same stem. Use `--test free` for a short selection probe and `--test benchmark` for the full run. Keep all other instances closed for measurements.

```sh
python3 driver-wasm-port/x86/serve.py --test free --port 0 --timeout 480 --out .bench/bn/free > .bench/bn/free.log
python3 driver-wasm-port/x86/report.py .bench/bn/free.log
```

Set DSF_LOW_DETAIL=1 to request reduced model detail. Check the progress receipt for lowDetail. DSF_MUTE=1 suppresses Web Audio on the test page. Use `--profile` with `--test drive` or `--test free` for a disposable 12-second DevTools CPU sample. Use `--breakdown` to time individual guest and API calls. These clock reads add measurable overhead. Keep profiling runs separate from timing measurements.

Use `--dispatch` on a short drive for a separate instrumented copy of the tuned module. The dispatch receipt lists the 512 most common indirect destinations during 90 driving frames. Direct branches within a compiled region do not enter the dispatcher. The counters occupy unused space between the address table and page permissions outside guest memory. The normal build contains no counters.

```sh
for n in 1 2 3; do
  python3 driver-wasm-port/x86/serve.py --test benchmark --port 0 --timeout 3600 --out ".bench/bn/run$n" > ".bench/bn/run$n.log" || break
done
python3 driver-wasm-port/x86/report.py --gate .bench/bn/run{1,2,3}.log
```

The timing check counts consecutive renderer submissions using performance.now(). It includes long frames. GPU timer queries are sampled separately. The motion screen checks 960×540 screenshots, HUD contrast and scene changes. Inspect screenshots for stalls and rendering defects before accepting any result. A process exit or menu frame alone cannot establish a pass.
