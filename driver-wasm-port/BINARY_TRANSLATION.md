# Translating the local PE

## Decision and evidence

The initial path is offline AOT plus measured, guarded fast paths. The generic backend **lost** the first timing comparison with v86. Only the clean shader-register scan has shown a repeatable performance win. There is no evidence yet that this backend can sustain gameplay. See [timings](PERFORMANCE.md).

| Tool | Role and limits |
| --- | --- |
| [pefile 2024.8.26](https://pypi.org/project/pefile/) | MIT. Host PE/COFF parser for actual section layout, directories and image. No instruction or Wasm backend. |
| [iced-x86 1.22.0](https://github.com/icedland/iced) | MIT. Decodes x86 in 16, 32 and 64 bit modes. We select PE32 addresses ourselves. No binary loader or Wasm output. |
| [Wasmtime 51.0.0 Python](https://github.com/bytecodealliance/wasmtime-py) | Apache 2.0 with LLVM exception. Host WAT assembler. Node and Chrome run the output directly. |
| [Unicorn 2.1.4](https://www.unicorn-engine.org/) | GPLv2 engine in host tests only. Maps the original image into i386 memory as a CPU oracle. No automatic Windows services or Wasm generation. |
| [Remill](https://github.com/lifting-bits/remill) | Apache 2.0. x86 semantics to LLVM bitcode. A PE loader, indirect control recovery, compatible LLVM backend, runtime and validation would still be necessary. Evaluated from project documentation only. |
| [McSema](https://github.com/lifting-bits/mcsema) | AGPLv3. x86 program lifting to LLVM. Archived in 2022. The OS, target ABI and toolchain burden remain. Documentation review only. |

The first four are pinned in requirements.txt and run against this executable. Full static disassembly cannot establish all branch destinations. Dynamic translation would reduce the offline frontier at the cost of browser compilation pauses and executable page invalidation. There is currently no observed need to translate writable memory dynamically. Revisit on the first observed generated-code call. Never continue into stale code.

## Implementation

tools/lift.py decodes from the real entry point, proven loop addresses, CRT pointer candidates (0xdc9664 to 0xdd6398 and 0xdd63a0 to 0xdd63bc, end exclusive), and tools/roots.txt. The original CRT controls ordering, conditions and null checks. The queue follows direct calls, branches and continuations until exhausted or the explicit block cap. No guessed return edges are needed. Calling instructions push the real return VA. ESP, ECX, EDX, stack cleanup and register saves remain guest instructions. Dispatch looks up a validated, original VA and uses a Wasm function table. The generated module contains no x86 decoder or interpreter.

On an unresolved transfer the worker stops at the guest VA. Run the local tools/discover.py after a build to link missing text targets into a paused Node test guest. Review changes to tools/observed.txt, rebuild and replay from entry. This is an offline feedback loop. Unknown instructions are recorded in build/missing.json. A block executes only its known prefix. Page violations, divide faults, bad alignment and x87 stack errors stop explicitly. build/coverage.json counts translated instructions with overlap. It cannot measure fraction of game logic working.

The generated functions use i32 register globals, width merges for subregisters, arithmetic flags and SIMD globals. Checked guest reads and writes share one virtual address space. The x87 implementation uses circular stack slots and f64, with selected operations rounded to f32 in single precision mode. Extended precision, status exceptions, denormals, directed rounding, 80-bit loads, all exceptional conversions, full MXCSR semantics and exact SEH transfers remain incomplete. CPU feature reporting is a fixed compatibility model. Supported locked operations rely on single-worker execution without a switch inside the translated operation. This is a subset translator.

At 0xbc7314 a Wasm SIMD helper scans valid same-bank records, tests both masked vectors and exits before changes. It leaves a final iteration for ordinary code to reproduce transient stack and register values. Aliasing with the scratch stack and invalid ranges disable the optimization. Set GENERIC=1 at build time to disable it entirely.

## Correctness gate

tests/oracle.py and tests/diff.mjs compare guest VAs, ordered control transfers (allowing skipped clean subiterations), EFLAGS, GPRs, all eight XMMs, the entire 1 MiB writable fixture and an unmapped read. Cases include mid-run dirty and masked changes, upload tails, real dot products, and a seven-instruction x87 absolute-value comparison and branch at 0x5b7dbf. These tests do not establish the behavior of the rest of the binary. Neither compiler output nor successful initialization is a frame.

## December 25 image

The expanded image contained 235,618 blocks, 1,421,653 translated instructions with overlap, and 48,021,198 Wasm bytes. At this checkpoint the 76 recorded stops were INT3 sites. Unreached targets can still require new code. The build now covers XLATB, ANDNPD, scalar SSE integer conversion with MXCSR rounding modes, x87 FXAM classification and widening the internal f64 representation to an 80-bit store. True extended precision and unmasked floating point exceptions remain incomplete. The MDXN integration is described in [the audit](REVERSE_ENGINEERING.md).

For an extended offline run, use `DSF_INPUT=1 DSF_DRIVE=1 DSF_BUDGET=3200000000 DSF_PROFILE=1 .venv/bin/python tools/discover.py`. The development harness sends Escape and Enter and later holds the up arrow. Timing of the button presses depends on the execution path. build/hot.json contains block-boundary samples and inter-present work from frames with at least 150 draw requests. The latest API at a sample is a hint about context, not a direct count of calls. The harness never certifies gameplay.

## December 26 direct branch regions

The previous image reloaded registers and dispatched through a table at every basic block. tools/fusion.py selects bounded groups by following statically known jumps, up to 12 blocks. Every original address keeps an entry wrapper so indirect transfers work from the outside. The generated region uses local GPRs and flags, direct forward branches, structured self-loops and a local branch table for backward transfers. It charges the original guest block budget at each internal edge and saves registers on explicit guest memory faults. Dynamic calls and returns still use the dispatcher. The development linker emits individual functions for newly discovered targets.

Use `FUSE=0 make build` for the one-block baseline. The first enabled build grouped 162,558 of 245,092 blocks. The image was 124,218,006 bytes. This includes target 0xb4cc34 from the Dec 25 browser stop. Runtime discovery can still reach an untranslated VA.

The differential suite runs 71 Unicorn cases, with 66 also repeated at budgets of 17 and 10,000 blocks. The short x87 cases have a stop inside a function so they run in single-step mode. tests/regions.mjs exercises two real loops at varying fuel limits and deliberately faults mid-loop to check restored state. A saved previous build can be compared by setting DSF_BASELINE to a local directory containing driver.wasm and dispatch.bin.

## December 26 branch and status optimization

Offline expansion starts with the original seeds and traced targets. It then scans indexed jump tables in the pinned text section and aligned callbacks paired with identifier strings in .rdata. This only proposes additional entry points. Runtime still reads the guest's index or function pointer. It does not assume the tables are exhaustive. A 12,000-block switch frontier and a 6,000-block callback frontier gave 263,092 compiled blocks, including 170,415 grouped entries. A direct branch can now join a region up to 4 KiB from its head, including both sides of the 0xbc2221 scan.

The status pass in tools/status.py tests a preceding comparison directly where the operand widths permit it. A full status write overwritten within a straight-line sequence may be removed. If a checked access could fault in between, the emitted code saves the operands and restores the retired flags on that exceptional edge. The transformation stops at carry consumers, partial flag writers and unclassified operations. Use STATUS=0 to disable it. New Unicorn fixtures cover the worker bit selection and lane selection functions, including bad pointers. The resulting 89 fixtures matched in 257 executions. The region suite now checks the 13-way jump at 0x4392f6 and four script math callbacks as well.

## Direct transfers and optional modules

The main image now expands short return sites and local branches after the profiled, switch and callback frontiers. Direct calls and static exits can use Wasm return_call if the target exists in the main image and there is fuel left. The x86 CALL still writes the original return address to the guest stack. Indirect branches and RET still go through checked dispatch. Use CHAIN=0 to compare the previous transfer path. A one-block baseline uses FUSE=0 CHAIN=0 STATUS=0. The 0x67a1d3 regression checks entry into the callee, return to 0x67a1f1, the final return and a write fault inside the callee.

After tools/lift.py, tools/cold.py follows direct edges cut by the main build budget and aligned code pointers in read-only tables. It emits bounded modules of up to 12,000 entries, plus an index under build/. This includes speculative entries. Unrecognized instructions still stop if executed. The browser fetches the index on a real in-range miss, checks the digest, address ranges, uniqueness and table offsets, and only loads the containing module. Its imports reuse the original memory, function table and CPU state. The loader never reads guest bytes as a module. Tests verify corrupt data rejection, reversed load order, a real RET, duplicate prevention and preservation of the existing table.

This December 26 build produced 20 optional modules with 221,507 more entries (98 MiB combined). Calls into a newly loaded module may cause a visible pause. No fallback emulator or server-side dynamic code generation is involved.
