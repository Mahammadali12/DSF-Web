# Local PE32 to WebAssembly port

The supported installation lives one directory above this tree. The [audit](REVERSE_ENGINEERING.md) identifies the exact input. Work on branch `codex/driver-native-wasm`. All generated code, local hashes, browser traces and captures stay under ignored build/. Never publish the generated image or data.

## Local build

From this directory, with uv, Python 3.13 and Node 24 available, run

```sh
make setup
make inventory
make test
.venv/bin/python server.py
```

Open [the local page](http://127.0.0.1:5192/) in a WebGPU-capable browser. Enable audio with the page button. The test URL with ?test stops early. After setup and inventory, `make serve` rebuilds and serves. The static server is loopback only. Keep it private since it exposes the local game to the browser. It serves allowlisted assets by range and sets isolation headers for shared memory. No Windows host, renderer, game process or compiler runs behind the page.

tools/codec.py expects a standalone FFmpeg Wasm module in the local reference checkout, or the same hash via DSF_DECODER. This local build prerequisite is independent of the BottleShip application and v86. The module is excluded from Git. A redistributable release would require a reproducible licensed codec build.

## Execution

1. tools/lift.py emits a Wasm function table, a compact address index, PE metadata and coverage diagnostics. See [translation](BINARY_TRANSLATION.md).
2. The module worker loads local data on demand. Read-only source chunks are 256 KiB, deduplicated, with a bounded memory cache and content-keyed OPFS storage. The worker copies the PE sections, installs imports and initializes thread state before executing the guest entry.
3. Wasm executes guest blocks until it yields for a service, a timeslice or a fault. The [Windows runtime](WINDOWS_RUNTIME.md) provides platform behavior. The UI sends input messages and receives diagnostic counters. An AudioWorklet consumes PCM.
4. WebGPU runs in the worker. The default page displays final local pixel buffers, with an optional direct OffscreenCanvas path. See [graphics coverage](GRAPHICS_BACKEND.md) and [measurement limits](PERFORMANCE.md).

The original checkout, native-port, BottleShip and Boxedwine remain separate references. See [remaining work](ROADMAP.md).
