# Port handoff

See [build instructions](ARCHITECTURE.md). The last shared status across approaches lives in [PLAN.md](../driver-sf-web/PLAN.md).

| Stage | Evidence and next gate |
| --- | --- |
| Audit | PE inventory and installation fingerprints available. Function boundaries and inferred signatures remain provisional. |
| Translation | 281,093 main blocks and 237,672 optional entries in 21 Wasm modules. Execute previously unobserved paths and extend the 257 differential comparisons. |
| Runtime | Guest threads, file reads, effects, audio buffers and four movies reached. Automate offline profile handling and verify audio quality. |
| Graphics | Original indexed draws and movie textures visible. Validate world composition, shadowing, exposure and repeated scene transfers. |
| Gameplay | Story starts with throttle and traffic. Verify saves, later Story missions and Free Drive separately. Record steering, collision, camera, traffic and streaming evidence. |
| Performance | Short independent Story tests at 540p are around 4–8 FPS depending on scene. The 30 FPS target is open. Page-check and fuel changes gave ~40% block-rate improvement; per-block dispatch, permission loads, and register save/restore remain the dominant costs. |

Run `make build` then `DSF_INPUT=1 .venv/bin/python tools/discover.py` to probe Escape and Enter through guest input. Omit DSF_INPUT for an idle run. Review build/frontier.json and tools/observed.txt. Rebuild the static image after discovery. A budget stop does not establish progression. Use `node tests/browser.mjs` with the server and a disposable Chrome debugging profile running on the configured loopback port.
