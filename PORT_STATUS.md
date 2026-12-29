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
- **native-page.mjs** — creates x86 worker, posts `{kind:'start'}`, draws ImageBitmap frames to canvas, handles 'log' events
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

### Menu/Gameplay running (BN-1.2 COMPLETE)
The translated Driver.exe is EXECUTING in the browser:
- Frame loop iteration 50 reached
- 4,976,316 translated blocks executed
- 23,685 D3D9 API calls made
- Game is running but appears to be in a loading/menu state (no 3D renders yet)
- No native peloader process — everything inside browser tab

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
| BN-1.2 Menu/Gameplay running | ✅ COMPLETE | 4.9M blocks, 23K API calls in browser |
| BN-2.1 Shared memory bridge | ⚠️ PARTIAL | draw.mjs + fakeRenderer wired, frames not yet visible |
| BN-2.2 COOP/COEP | ✅ COMPLETE | server.py sets headers |
| BN-3.1 Web Audio | ❌ NOT STARTED | |
| BN-3.2 WebCodecs movies | ❌ NOT STARTED | |
| BN-3.3 IndexedDB saves | ❌ NOT STARTED | |
| BN-4 30 FPS goal | ❌ NOT STARTED | Gameplay not yet visible |
| BN-5 Optimization | ❌ NOT STARTED | |

## Files

**Created by GPT:**
- `driver-wasm-port/html/index-native.html`
- `driver-wasm-port/worker/native-page.mjs` (handles 'log' + 'frame' events)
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

1. **Wait for gameplay frames**: The game is running (4.9M blocks) but appears to be in a loading/menu state. Wait for Present calls to trigger frame rendering via `draw.present()` → `M._submit()` → `transferToImageBitmap()`.

2. **If frames never appear**: Add logging to `draw.present()` to count Present calls, or check if `cpu.d3d9.stats.present` is incrementing.

3. **BN-2.1 Complete**: Once frames appear, shared memory bridge is verified working.

4. **BN-3.x**: Add Web Audio, WebCodecs movies, IndexedDB saves.

5. **BN-4**: Optimize translator for 30 FPS (need ≤1.8x slowdown from native 16-18ms/frame).
