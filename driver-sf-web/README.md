# Driver: San Francisco — Browser Port

Open a URL and play Driver: San Francisco in a browser tab. No server-side streaming, no cloud — the game runs client-side via [BottleShip](https://github.com/jenissimo/bottleship), a WebAssembly x86 Windows emulator with Win32/DirectX HLE.

## What this is

BottleShip loads the original Windows `Driver.exe` (PE32/i386) inside a v86 x86 emulator running in a Web Worker. Every Win32/DirectX call the game makes is intercepted and reimplemented on top of Web APIs (WebGPU for graphics, WebAudio for sound, OPFS for files). The game binary itself is unmodified.

## What works / what's stubbed

**BottleShip already covers** these DLLs imported by Driver.exe:
`kernel32`, `user32`, `gdi32`, `advapi32`, `ole32`, `oleaut32`, `shell32`, `shlwapi`, `winmm`, `ws2_32`, `wininet`, `iphlpapi`, `imagehlp`, `dbghelp`, `d3d9`, `d3dx9_36`, `ddraw`, `dinput8`, `dsound`, `binkw32`, `xinput1_3`

**Stubbed in this port** (DLLs BottleShip didn't ship):
- **DfEngine.dll** — Ubisoft's engine core. `GetDFEngine()` returns a zero-filled stub interface pointer. The game can null-check and degrade gracefully.
- **ubiorbitapi_r2_loader.dll** — Uplay OrbitClient. All methods return failure codes; the game plays offline without Uplay.
- **WINHTTP.dll** — All functions return NULL handles / FALSE; the game takes its offline branch.

## Files

```
driver-sf-web/
  PLAN.md              # detailed plan, status, and next steps
  driver-sf.wgb        # the Driver .SF bundle (3.9 GB) — symlinked into bottleship/public/
  staging/             # staged game files used to build the WGB (not committed)
  bottleship/          # BottleShip source (modified with stub modules)
```

## Build & run

### 1. Start the BottleShip dev server

```bash
cd "/home/maqa/Driver - San Francisco/driver-sf-web/bottleship"
bun run dev
# Server: http://localhost:5174/
```

### 2. Open Driver SF in Chrome (with WebGPU)

BottleShip renders via WebGPU. You need Chrome/Edge with WebGPU enabled. On a headless Linux box without a GPU, use SwiftShader's software Vulkan:

```bash
google-chrome --enable-gpu \
  --enable-features=Vulkan,WebGPU \
  --vulkan-provider=swiftshader \
  --ignore-gpu-blocklist \
  --no-sandbox \
  "http://localhost:5174/?game=dev&load=/apps/external-wgb/driver-sf.wgb"
```

The `?game=dev&load=...` URL tells BottleShip to run the bare emulator and load the Driver SF WGB bundle.

### Alternative: "Load File…" in the UI

Open `http://localhost:5174/`, click **Load File…**, and select `driver-sf.wgb`.

## What to test

Play through each mission and note any crashes, missing APIs, or missing behavior. When something breaks:

1. Open the Browser console (F12) — BottleShip logs unimplemented thunks
2. Check `window.__BS__.harness` or `report()` for diagnostics
3. Add stub implementations in `driver-sf-web/bottleship/src/worker/modules/`
4. Add API descriptors in `driver-sf-web/bottleship/src/worker/api/`
5. Register new modules in `emulator.worker.ts`

## Validation

```bash
cd bottleship
bun run typecheck        # TypeScript compiles cleanly
bun tools/validate-stub-tables.ts        # no stub shadows real handler
bun tools/validate-api-export-uniqueness.ts # no duplicate exports
```

## License

BottleShip is under its own LICENSE (see `bottleship/LICENSE`). This port adds stub modules for Driver: San Francisco. You must supply your own legally-owned copy of Driver: San Francisco (the `driver-sf.wgb` bundles your game files and is not redistributable).
