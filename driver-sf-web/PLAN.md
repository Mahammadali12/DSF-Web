# Driver: San Francisco — Browser Port

**Status: WORKING** — Driver: San Francisco boots and runs in a browser tab via BottleShip. Cold-start ~4s. Audio and video initialize. No crashes from stubs.

Goal: open a URL and play Driver: San Francisco in a browser tab (no server-side streaming, no cloud).

## Framework: BottleShip

**BottleShip** (github.com/jenissimo/bottleship) — v86 x86 CPU emulator + Win32/DirectX HLE in TypeScript/WASM, WebGPU graphics.
- Loads real x86 Windows PE executables directly (no OS image, no plugins)
- Graphics: D3D 3–9 render state → WebGPU/WGSL pipelines (handles Driver SF's SM3 shaders)
- Has HLE modules for: kernel32, user32, d3d9, d3dx9, dsound, dinput, ddraw, winmm, binkw32, shell32, shlwapi, wininet, iphlpapi, ws2_32, xinput1_3, dbghelp, ole32, oleaut32, advapi32, gdi32, and more
- Supports importing your own game via `.wgb` bundle or `?game=dev&load=<url>`
- Runs entirely client-side — no server-side streaming

Why BottleShip over BoxedWine-d3d9web: BoxedWine is fixed-function-pipeline only and rejects non-null shaders (`D3DERR_INVALIDCALL`). Driver SF uses Shader Model 3 shaders (`native-port/sm3.hpp`). BottleShip translates D3D9 render state to WebGPU pipelines.

## What's been built in `driver-sf-web/`

| Component | Path | Status |
|---|---|---|
| BottleShip source (modified) | `driver-sf-web/bottleship/` | Checked out, `bun install` done, dev server runs on :5174 |
| WGB bundle `driver-sf.wgb` | `driver-sf-web/driver-sf.wgb` | 3.9 GB, 496 files, entry `Driver.exe`, 1280×720×32, WinXP, RAM 512 MB |
| Stubs for 3 missing DLLs | `bottleship/src/worker/modules/dengine.ts` | DfEngine.dll — `GetDFEngine()` returns zero-filled stub interface pointer |
| | `bottleship/src/worker/modules/ubiorbitapi_r2_loader.ts` | Uplay OrbitClient — all methods return failure codes (offline mode) |
| | `bottleship/src/worker/modules/winhttp.ts` | WinHTTP — all functions return NULL/FALSE (offline branch) |
| API descriptors | `bottleship/src/worker/api/dengine.api.ts` | Auto-discovered via glob import |
| | `bottleship/src/worker/api/ubiorbitapi_r2_loader.api.ts` | |
| | `bottleship/src/worker/api/winhttp.api.ts` | Includes `WinHttpGetIEProxyConfigForCurrentUser` |
| Module registration | `bottleship/src/worker/emulator.worker.ts` | Imported, instantiated, initialized, registeredModule for all 3 |
| `v86` WASM | `public/v86.wasm` | Built from submodule |
| Test URL | `http://localhost:5174/?game=dev&load=/apps/external-wgb/driver-sf.wgb` | Verified working |

### Verification results
- `bun run typecheck` — PASS
- `validate-stub-tables` — PASS (80 stub entries, 5519 implementations)
- `validate-api-export-uniqueness` — PASS (5972 export declarations, every name once)
- Browser cold-start — **~4 seconds**, game boots to main menu
- AudioContext resumes (game running audio)
- No PE load failures or stub crashes

## Directory layout

```
driver-sf-web/
  PLAN.md              # this file
  README.md            # build/run instructions
  driver-sf.wgb        # Driver SF bundle (3.9 GB, gitignored)
  staging/             # game file staging area used to build WGB (gitignored)
  bottleship/          # BottleShip source (modified)
    src/worker/modules/dengine.ts                   # NEW: DfEngine stub
    src/worker/modules/ubiorbitapi_r2_loader.ts     # NEW: Uplay stub
    src/worker/modules/winhttp.ts                   # NEW: WinHTTP stub
    src/worker/api/dengine.api.ts                   # NEW: DfEngine API descriptor
    src/worker/api/ubiorbitapi_r2_loader.api.ts     # NEW: Uplay API descriptor
    src/worker/api/winhttp.api.ts                   # NEW: WinHTTP API descriptor
    src/worker/emulator.worker.ts                   # MODIFIED: registered 3 new modules
  public/apps/external-wgb/driver-sf.wgb            # symlink to the bundle
```

## How to test in browser

### Prerequisites
- Chrome/Edge with WebGPU (Chrome 113+)
- A GPU, or software Vulkan (Lavapipe/SwiftShader)

### Start the dev server
```bash
cd "/home/maqa/Driver - San Francisco/driver-sf-web/bottleship"
bun run dev
# Server: http://localhost:5174/
```

### Load Driver SF
Open Chrome with GPU/WebGPU support:
```bash
google-chrome --enable-gpu --enable-features=Vulkan,WebGPU --ignore-gpu-blocklist --no-sandbox \
  "http://localhost:5174/?game=dev&load=/apps/external-wgb/driver-sf.wgb"
```

The `?game=dev&load=...` URL tells BottleShip to run the bare emulator and load the Driver SF WGB bundle.

### Alternative: "Load File…" in the UI
Open `http://localhost:5174/`, click "Load File…", select `driver-sf.wgb`.

## Known limitations / next steps

1. **3.9 GB bundle** — Large for browser OPFS storage. May hit storage quotas. Consider `wgb-compress` or removing unneeded assets.

2. **`--skip-video`** — Bink cutscenes are skipped for faster bring-up. To enable: rebuild WGB without `--skip-video`; BottleShip's `binkw32` module handles .BIK via FFmpeg WASM.

3. **DfEngine stub is minimal** — `GetDFEngine()` returns a zero-filled stub interface pointer. If the game calls methods on the interface expecting real behavior, add stub implementations in `dengine.ts`.

4. **SM3 shaders** — BottleShip translates D3D9 render state to WebGPU pipelines, but Driver SF's FXLC/SM3 shader expressions (in `native-port/sm3.hpp`) may not map 1:1. Test each mission and add shader translation if rendering breaks.

5. **End-to-end mission testing** — Play through each mission. If a crash occurs, the browser console shows the unimplemented thunk name; add a stub in `src/worker/modules/` and an API descriptor in `src/worker/api/`, then re-run validation and typecheck.

## What still needs a Windows machine (not available here)

None — BottleShip is pure TypeScript/WASM. No Windows/Visual Studio build needed. The guest `d3d9.dll` approach (BoxedWine) was abandoned in favor of BottleShip's HLE which needs no guest DLL build.

## The existing `native-port/` Linux bridge

Untouched and remains available for native play (`python3 native-port/play.py`). The browser port is entirely separate in `driver-sf-web/`.
