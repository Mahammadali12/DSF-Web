# Native PE32 loader/bridge for Driver: San Francisco

`peloader` is a freestanding **32-bit Linux ELF** that loads `Driver.exe`
(PE32/i386) entirely in user space and binds its Windows imports to native
shims running in the same process. No Wine, no Proton, no PE loader from the
kernel.

## Why 32-bit

`Driver.exe` is i386 code. Only a 32-bit process can execute it, so the loader
is built `-m32 -static -nostdlib` with no libc (this machine has no i386
multilib; the kernel's IA32 compatibility layer runs it directly).

## What it does

1. Maps the image at its fixed base `0x400000` (the PE has
   `RELOCS_STRIPPED`, so it cannot be relocated).
2. Copies all five sections from their real file offsets.
3. Walks the import directory and rebinds every IAT slot:
   * 385/385 imports resolve — Direct3D 9 / D3DX, DfEngine, Uplay OrbitClient,
     Bink, XInput, DirectSound, DirectInput8, DirectDraw, KERNEL32, USER32,
     ADVAPI32, SHELL32, ole32, OLEAUT32, WINMM, imagehlp, dbghelp, SHLWAPI,
     WS2_32 ordinals, WINHTTP, WININET, IPHLPAPI.
   * Named imports match a hand implementation first, then an auto-generated
     stdcall stub (`imports_gen.h`) that pushes the name, logs it, and returns
     with the mapped argument byte count. Unidentified signatures remain
     a risk if a fallback is reached.
   * Ordinals are keyed as `dll|#n` so `#2` from XINPUT does not collide with
     `#2` from OLEAUT32.
4. Builds a TEB/PEB, points `FS` at it (`set_thread_area`), and installs the
   PE's own static TLS block (index + template copy) so `__declspec(thread)`
   reads resolve. Runs the PE TLS callbacks.
5. Jumps to the PE entry point (`0x00c2fbd0`, the MSVC CRT startup).

MSVC **thiscall** imports (`OrbitClient`, `SavegameInfo`) get dedicated thunks:
`this` is in `ECX`, so the shim pushes `ECX`, calls a cdecl body, drops it and
returns with the exact stack-argument byte count.

## Launch

From the installation directory, run

```sh
python3 native-port/play.py
```

The launcher starts both the i386 game process and the native SDL2/OpenGL
renderer. Running `peloader` directly is a headless debugging mode.
Use the arrow keys and Enter in the menus. Choose Story to play. The default
driving controls in `media/InputControlSet1.txt` use Up for the accelerator,
Left and Right to steer, Down to brake or reverse, and Space for the handbrake.
Escape opens the pause menu. Close the SDL window to exit.

The launcher uses the installation's local Ubisoft profile. The game may
write configuration, replays and autosaves. The loader adapts the mapped
image and the chapter script in memory. The installed PE and resource
archives are left unchanged.

## Build

Use an x86-64 Linux system with i386 execution enabled, Python 3, binutils,
GCC with i386 code generation, G++ with C++17 support, SDL2 development files
and a desktop OpenGL 3.3 driver with S3TC texture support.

```sh
./native-port/build_peloader.sh
```

## How frames reach the screen

* `draw.inc` records D3D9 state and indexed or immediate geometry, resolves
  constant table entries against the current effect, and sends batches over
  a local socket. `bridge.h` defines the fixed-width wire format.
* `effect.inc` handles D3DX effect parameters and finds the first SM3 pass.
  `sm3.hpp` translates its instructions to GLSL. `pipeline.hpp` binds vertex
  declarations, textures, constants and render targets. `renderer.cpp` handles
  SDL events, sprites, HUD drawing and presentation.
* `package_tag` supplies the missing MDXN reader for the global city package
  using the game's own resource constructor. Without this reader the global
  submodels never register and the regional model queue overflows.
* Each presentation returns keyboard state to the i386 process. The bridge
  exposes it through both Windows messages and DirectInput.

## Limitations

The bridge targets the installed Driver.exe build and offline play. It
uses a 1280×720 window, a simplified HDR resolve and a subset of D3D9.
Shadows, sky, reflections, some HUD elements and post-processing can
differ from the original. Some Win32 APIs and online services are stubbed.
Game audio is incomplete. Movies are skipped by default, including the
first story intro. Experimental external playback via `DSF_MOVIES=1` needs
FFplay and can stall story transitions. Later missions are unverified.

## Testing

`DSF_CAPTURE=/tmp/dsf` writes a PPM every 300 presentations. For regression
testing only, `DSF_TEST` accepts space-separated triples of start frame,
SDL key name and hold length in frames. It disables VSync through the last scheduled event. Set `DSF_CAPTURE_UNTIL`
to the last frame to capture. Replays operate
on the active profile, so use a separate test profile for menu automation.

To exercise resource locks, view lifetimes, block compression and bounds
from the game directory, run

```sh
gcc -m32 -static -nostdlib -ffreestanding -fno-stack-protector -fno-pic -no-pie -fno-builtin -O2 -o /tmp/dsf-resource-test native-port/test_resources.c
/tmp/dsf-resource-test
```
