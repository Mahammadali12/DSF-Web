# Windows compatibility status

runtime/process.mjs maps the fixed image and installs Windows calls and COM vtables. Each service specifies stack words including any COM this pointer. The guest owns its stack, return addresses and register convention. Missing imports stop with a trace. Some implemented entries have deliberately narrow behavior or return defaults. Success through startup only tests one path.

* runtime/virtual.mjs tracks guest reservations, committed pages, protection and release. The 1 GiB guest address range shares Wasm memory with a separate dispatch index and metadata outside the guest. Heap allocations and service tokens occupy disjoint ranges.
* runtime/threads.mjs multiplexes guest threads in one worker. Blocking, suspended threads, events, semaphores, mutexes, sleeps and critical sections affect scheduling. The scheduler saves general registers, FS, flags and floating point state. This leaves parallelism, wakeup ordering, full teardown, callbacks and exception dispatch to verify. A fixed CPU model and cooperative scheduling can change timing.
* runtime/files.mjs resolves Windows paths, enumeration and seek/read calls against the local manifest. The translated worker mounts IndexedDB for offline.ini, graphics.ini and autosave.dat. Other writes, including replays, use an in-memory overlay.
* runtime/input.mjs handles DirectInput keyboard and relative mouse state and buffered events, virtual keys and one XInput pad. The page releases held keys on blur. Verify game actions separately.
* runtime/sound.mjs transports secondary stereo PCM16 buffers from the guest to the AudioWorklet in runtime/pcm.mjs. The Wwise pool request at guest return address 0x847fea receives ordinary read/write data. The browser never executes the pool. The stream thread uses WaitForMultipleObjectsEx with cooperative event handling. User APC delivery remains unsupported. The planar FFmpeg decoder sends Bink audio separately to the same worklet.
* Local Winsock/event behavior and offline errors are partial. No online service is connected. No authentication, licensing or service access is granted by the runtime.

## Regression checks

Run `node tests/runtime.mjs` on a built image. `node tests/boot.mjs` writes a longer execution trace to build/boot.json. The field reason distinguishes a budget boundary from an actual stop. Addresses are guest VAs.
