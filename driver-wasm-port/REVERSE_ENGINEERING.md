# Driver PE32 evidence

All addresses below are virtual addresses in the local retail-format executable. No symbols from a different build are assumed. Rebuild the inventory with `make inventory`. This reads the installation without writing to it.

| Input | Value |
| --- | --- |
| Driver.exe SHA-256 | `c79987b0548f7130337c3f295c8fe269e120ceddad55c1159e6f5cbc6aa26616` |
| Installation manifest SHA-256 | `4621d2f59d4ef3764e7306296d85fa8afb04ab90d6e9aca872003460b7717102` |
| Files | 593, 6,400,756,515 bytes. Loose binaries and configuration plus bin, Common, Input, Install, Locale and media. Profiles excluded. |
| Image | i386 GUI, base 0x400000, size 0x19c0000, entry 0xc2fbd0, relocations stripped |
| Static TLS | 228 bytes from 0x1d77000, index at 0x1d70d24, first callback slot at 0xdd63c4 is null |
| Exports | 158, including decorated AK sound engine functions. This indicates linked audio code, not a guarantee of working Wwise. |
| Imports | 385 in 23 DLLs. Native bridge stubs and API arity lists are not behavioral verification. |

The baseline is the local DSF-Web master a041e57, with an existing modified driver-sf-web/PLAN.md. The independent native-port is tracked in that repo. The local driver-sf-web/bottleship checkout is on main b8f6235 with v86 b50ef26c on codex/driver-simd. Both were clean. There is also a separate older driver-web directory without its own Git metadata and an ignored Boxedwine experiment. None is built into this runtime.

## Inventory outputs

* build/files.json contains every relative filename, size and SHA-256. Its aggregate digest covers the sorted compact JSON files map, before pretty printing.
* build/pe.json records sections, file offsets, flags, TLS, data directories, exports and every IAT slot, signature evidence, classification and static references. Wine 11 spec files from the previous local experiment are optional audit inputs only. With those present 339 signature estimates have medium confidence, 27 use decorated byte counts, 17 are low confidence, and GetDFEngine and SHELL32 #155 remain unknown. Types are ABI categories. This does not verify return values, structure layouts or callbacks.
* build/functions.json.gz records 57,773 possible starts. Entries and exports are higher confidence. The next candidate is only a bound estimate. Hot and cold code may be noncontiguous. Aligned data pointers can also reference switch cases. build/blocks.tsv.gz records decoded runs with exclusive ends. build/xref.tsv.gz records branch, direct call and IAT references in hex. build/unresolved.json.gz retains unsupported control flow, including register calls, possible virtual calls and indexed jumps.
* build/inventory.json gives mnemonic counts for 2,608,726 candidate instructions from recursive descent. 245,243 use an XMM register in the first two operands, 76,929 have an x87-like mnemonic, 482 use MMX registers. 708,877 are stack operations, 1,181 have FS overrides, 218 are locked. Of 168,593 direct calls, targets number 27,317. There are 17,034 indirect calls, 1,420 indirect jumps and 931 possible table sites. The 16,141 unresolved sites include non-IAT indirect transfers. Static counts can include data and miss runtime entries. They are not execution frequencies.
* build/missing.json records exact stop addresses in the generated translation. This is a separate, smaller set than the unresolved inventory. Symbols in this file are disassembler descriptions.

## Recovered paths

The entry calls 0xc47f52 (cookie initialization inferred from its constant and time/process imports), then jumps to 0xc2fa52. The helper at 0xc37bac pushes the previous FS:[0] chain and installs an SEH frame. Startup subsequently creates a heap and resolves FLS methods through GetProcAddress. These are directly observed instructions. The PE's lack of a relocation directory requires a fixed virtual layout. Neither runtime code generation nor the absence of self-modification has been proven. Imports of VirtualProtect, LoadLibrary and GetProcAddress are evidence of capability only.

The prior BottleShip city trace attributed 2,855,222 visits in 7.04 s to 0xbc7314. The loop in 0xbc72d0 compares masked register pairs with PAND, PCMPEQD and MOVMSKPS, calling 0xbc79e0 with ECX plus four stack arguments on differences. 0xbc6fa0 uploads groups of four records with a scalar tail and calls 0xbc6ec0. Shader register roles are inferred from access patterns and previous trace analysis. 0x408860 computes a 4-component floating dot product and splats the result, with two stack inputs and ECX. No vehicle or physics meaning is asserted.

## Execution evidence from the port

The first startup failure ended in a CRT pure virtual error during cleanup. Directory creation had returned an access error for an existing parent. Providing manifest and profile ancestors let the same code continue. GetWindowLongA consumes two words, ReportEventA nine, and SetFilePointerEx five including the by-value 64-bit distance. An extra texture factory parameter shifted the dimensions, corrupting a later copy. These are runtime faults independent of the static import count.

The original entry and CRT initialization execute in Wasm. Several new threads start at 0x922c90. The loaded D3DX effects include embedded shader bytecode even when the device shader creation counters remain zero. The identity of the looping second movie as a menu background is an inference until real input and visible UI confirm it. The DFEngine DLL appears to serve advertising based on local identification. Its offline initialization failure conveys no online access.

## City package reader

Without an MDXN graphics provider, the game overran the 16,384-entry table preceding 0x188a6b8. Reproductions faulted at 0x6a595c and 0xbaa351. The local reference identifies a missing reader in the global city package. On the pinned build the translated call at 0x8579a3 yields to a runtime adapter. It checks the package tag and empty provider slot, runs the game's 0xbb9700 constructor as translated guest code and resumes the 0x8fb340 call. A subsequent run processed 14 MDXN tags with one constructed provider and passed the former crash. No installation bytes are edited.
