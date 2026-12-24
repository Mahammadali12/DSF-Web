# Port handoff

See [build instructions](ARCHITECTURE.md). The last shared status across approaches lives in [PLAN.md](../driver-sf-web/PLAN.md).

| Stage | Evidence and next gate |
| --- | --- |
| Audit | PE inventory and installation fingerprints available. Function boundaries and inferred signatures remain provisional. |
| Translation | Real x86 code runs as Wasm from the PE entry. Expand the direct image from measured transfers and extend the differential suite. |
| Runtime | Guest threads, file reads, effects, audio buffers and two movies reached. Test navigation using real input. |
| Graphics | WebGPU video visible. Verify shader translation against original indexed draws, recover texture bindings and render frontend and world. |
| Gameplay | Pending. Verify saves, Story and Free Drive separately. Record steering, collision, camera, traffic and streaming evidence. |
| Performance | No independent gameplay sample. Qualify the 540p run before raising resolution. |

Run `make build` then `DSF_INPUT=1 .venv/bin/python tools/discover.py` to probe Escape and Enter through guest input. Omit DSF_INPUT for an idle run. Review build/frontier.json and tools/observed.txt. Rebuild the static image after discovery. A budget stop does not establish progression. Use `node tests/browser.mjs` with the server and a disposable Chrome debugging profile running on the configured loopback port.
