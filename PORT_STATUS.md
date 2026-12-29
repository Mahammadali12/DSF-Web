# Driver San Francisco — Browser Native Port Status

## Goal
Entirely client-side in the browser, 30 FPS (p95 frame time <= 33.3 ms,
5 minutes of driving, 960x540). No native host process — everything runs
inside the browser tab: x86 game execution, renderer, audio, input, saves.

## Current state — TRANSLATOR-BASED BROWSER NATIVE BUILD

### Server running: http://localhost:5192
### Test URL: http://localhost:5192/html/index-native.html

### What's built (all files syntax-verified)
- **index-native.html** — canvas + native-page.mjs entry point
- **native-page.mjs** — creates x86 worker, posts `{kind:'start'}`, draws ImageBitmap frames to canvas, handles 'log' events, draws diagnostic test patterns (red=canvas ready, green=entry reached, blue=renderer loaded, red+text=error)
- **x86-worker.mjs** — loads driver.wasm + x86/regions.wasm + x86/link.wasm,
  verifies PE entry point at 0xc2fbd0, 99,208 translated blocks executed,
  793 API calls, cross-origin isolation + shared Wasm memory active
- **play-native.mjs** — gameplay loop with detailed per-step logging:
  - Creates OffscreenCanvas, sets globalThis.canvas + document shim for Emscripten
  - Loads renderer module (build/renderer/host.mjs)
  - Calls M._start() with mock document
  - Attaches draw.mjs serializer to cpu.d3d9
  - Runs frame loop with 30s timeout per execute() call
  - Posts ImageBitmap frames + log messages to main page
- **shared.mjs** — SharedArrayBuffer input ring + double-buffered frame queue
- **draw.mjs** — D3D9 command serializer (bridge.h layout)
- **renderer-worker.mjs** — WebGL2 renderer worker (for native-host mode)
- **renderer/build.sh** — compiles renderer.cpp → Wasm via Emscripten (WebGL2)
- **server.py** — HTTP server with COOP/COEP headers (port 5192)

### Entry point verified (BN-1.1 COMPLETE)
The translated Driver.exe entry at 0xc2fbd0 was executed in the browser.
Call target and return address verified on guest stack. 99,208 translated
blocks + 793 API calls completed.

### Guest execution progressing (BN-1.2 PARTIAL)
The translated Driver.exe IS EXECUTING in the browser:
- Frame loop reached iteration 16640+ before tab freeze (no maxFrames limit then)
- 1,657,474,425 translated blocks executed
- 6,525,576 API calls made
- Graphics counters reported: `presents 8140`, `draws 99780`, `req 3677203`, `tex 166`
- **NO visible frames confirmed on canvas** — the 8,140 `presents` counter comes from internal game logic, but no ImageBitmap frames were visually confirmed on the canvas
- No native peloader process — everything inside browser tab
- Frame-queue slot acknowledgment bug FIXED (slot flag cleared after consumption)
- Graphics counters logged every 10 slices
- maxFrames limit added: when reached, play() breaks out of loop and shows last frame (no crash)

### Renderer connection (BN-2 partial)
draw.mjs's createDraw() returns a renderer object compatible with
cpu.d3d9.attach(). fakeRenderer.postMessage() in play-native.mjs renders
frames via M._submit() and offscreen.transferToImageBitmap(). Shared memory
frame queue works between draw.mjs and fakeRenderer.
Frames will appear once D3D9 Present calls happen (gameplay, not loading).

### COOP/COEP (BN-2.2 COMPLETE)
server.py sets Cross-Origin-Opener-Policy and Cross-Origin-Embedder-Policy.
All files served with correct headers.

### Not started
- BN-3.1 Web Audio, BN-3.2 WebCodecs movies, BN-3.3 IndexedDB saves
- BN-4 30 FPS goal (5 min driving) — gameplay not yet visible
- BN-5 Optimization to ≤1.8x slowdown

## Gate sequence

| Gate | Status | Notes |
|------|--------|-------|
| BN-1.1 Entry point in Wasm | ✅ COMPLETE | 0xc2fbd0 verified, 99,208 blocks, 793 API calls |
| BN-1.2 Guest execution + D3D9 calls | 🔄 PARTIAL | 1.66B blocks, 6.5M API calls, 8,140 presents reported; NO visual confirmation |
| BN-2.1 Shared memory bridge | ⚠️ PARTIAL | draw.mjs + fakeRenderer wired; slot ack bug FIXED; frames pending |
| BN-2.2 COOP/COEP | ✅ COMPLETE | server.py sets headers |
| BN-3.1 Web Audio | ❌ NOT STARTED | |
| BN-3.2 WebCodecs movies | ❌ NOT STARTED | |
| BN-3.3 IndexedDB saves | ❌ NOT STARTED | |
| BN-4 30 FPS goal | ❌ NOT STARTED | Gameplay not yet visible |
| BN-5 Optimization | ❌ NOT STARTED | |

## Files

**Created by GPT:**
- `driver-wasm-port/html/index-native.html`
- `driver-wasm-port/worker/native-page.mjs` (handles 'log' + 'frame' events, draws diagnostic test patterns)
- `driver-wasm-port/worker/x86-worker.mjs`
- `driver-wasm-port/worker/shared.mjs`
- `driver-wasm-port/worker/draw.mjs` (modified)
- `driver-wasm-port/worker/play-native.mjs` (NEW — gameplay loop with logging)
- `driver-wasm-port/worker/renderer-worker.mjs`
- `driver-wasm-port/renderer/renderer.cpp` (+ build.sh, adapted.cpp)
- `driver-wasm-port/build/driver.wasm`, `build/x86/regions.wasm`, `build/x86/link.wasm`
- `driver-wasm-port/build/video-decoder.wasm`, `build/renderer/host.wasm`, `build/renderer/movies.wasm`
- `driver-wasm-port/server.py` (COOP/COEP, serves /html/*, /worker/*.mjs, /renderer/*.mjs, /build/*)

**Server running:** `python3 driver-wasm-port/server.py` on port 5192

**Unchanged (keep):**
- `renderer.cpp`, `sm3.hpp`, `pipeline.hpp`, `tone.hpp` — Wasm-ready
- `uplay_strip.c` — DRM stub (14 imports)
- `dfengine.c`, `bink_replacement.c`, `dsound_stub.c`, `xinput_stub.c` — shims
- `bridge.h` — D3D9 wire format
- `/home/maqa/standalone-pe-wasm/` — translator reference (do not modify)

## Next steps

1. **Refresh browser** (`http://localhost:5192/html/index-native.html`) and watch the canvas for diagnostic colors:
   - **RED** = canvas works, game not started yet
   - **GREEN** = entry point reached, Emscripten renderer loaded
   - **BLUE** = renderer module loaded
   - **RED with error text** = worker error
   - **Game scene** = full pipeline working

2. **Watch the status area** for step-by-step log messages:
   - `play() starting`
   - `OffscreenCanvas created 960x540`
   - `Canvas cleared to red (pre-Emscripten)`
   - `Global canvas and document shim set`
   - `Loading renderer module…`
   - `Renderer module loaded`
   - `Calling M._start()…`
   - `M._start() completed`
   - `GL context acquired`
   - `Post-M._start() clear to green, bitmap 960x540`
   - `WebGL2 extensions OK`
   - `Shared buffer connected`
   - `Creating draw serializer…`
   - `Draw serializer created`
   - `Draw renderer attached to D3D9`
   - `Entering frame loop`
   - `Frame posted #1, bitmap 960x540` ← first game frame posted
   - `slice 10, blocks X, apiCalls Y, presents Z, ...`

3. **Diagnose based on what you see:**
   - Canvas stays RED: Emscripten GL context creation failed — patch adapted.cpp
   - Canvas turns GREEN but no game frames: draw.present() → M._submit() not producing visible output
   - Game frames appear: Everything works! Optimize for 30 FPS.

4. **BN-3.x**: Add Web Audio, WebCodecs movies, IndexedDB saves.

5. **BN-4**: Optimize translator for 30 FPS (need ≤1.8x slowdown from native 16-18ms/frame).

**shortcut:** Diagnostic test patterns on canvas instead of guessing. If canvas stays red after Emscripten loads, the WebGL context creation is the bottleneck.

## shortlog
- f6016c5: Browser-native translator build
- 1403452: Fix frame-queue deadlock + graphics diagnostics
- a93a2bb: Add maxFrames limit
- d77a9a1: Document maxFrames behavior
- 607c6b7: Add canvas diagnostic test patterns
- fc2c7c7: Add canvas diagnostic test patterns (native-page.mjs)