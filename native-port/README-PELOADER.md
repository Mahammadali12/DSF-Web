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
Left Shift switches between driving and the aerial view when the mission
allows it. Use WASD in the aerial view. Left Ctrl activates boost when
available. Escape opens the pause menu. Close the SDL window to exit.

The launcher uses the installation's local Ubisoft profile. The game may
write configuration, replays and autosaves. Before starting the game,
`play.py` copies each distinct local `autosave.dat` to
`native-port/profile-backups/<player>/<sha256>.dat`. These copies stay
local and are ignored by Git. To restore one, close the game and copy
it to `Ubisoft/Driver San Francisco/<player>/savegames/autosave.dat`.

The launcher locks the offline profile directory before making backups.
Close the current session before starting another one with the same saves.
The loader inherits the lock so it can finish a write if the launcher exits.
Separate installations with independent profile directories can run together.
Launching the loader directly bypasses this protection.

For the supported 1.04 build, `checkpoints.inc` stages a replacement of
`savegames/autosave.dat` beside the previous file. On close it checks for
write failures and the expected 19,704-byte size, flushes the file and
renames it over the previous save. A partial write leaves the previous
checkpoint in place. An abrupt exit may leave a temporary file. The bridge
does not change mission completion flags or choose when the game saves.
The installed PE and resource archives are left unchanged.

## Build

Use an x86-64 Linux system with i386 execution enabled, Python 3.8+, binutils,
GCC with i386 code generation, G++ with C++17 support, SDL2 development files
and a desktop OpenGL 3.3 driver with S3TC texture support.

```sh
./native-port/build_peloader.sh
```

## Sound and movies

Install the `ffmpeg` executable with Bink video and audio support. The
launcher decodes the local movie data and sends Y, Cr, Cb and optional
full-resolution alpha planes to the game's texture locks. The game controls the frame rate, pause,
transitions and overlays. The current audio mix selects English dialogue
and shared music and effects.

For sound use `paplay` with PulseAudio or PipeWire's PulseAudio server.
The launcher uses ALSA's `aplay` when `paplay` is absent. Wwise stereo
PCM comes from DirectSound buffer updates on a separate pipe. Movies
have a separate stream. Both use 48 kHz, 16-bit stereo samples.

* `DSF_MUTE=1` turns off both audio streams.
* `DSF_SKIP_LOGOS=1` skips embedded movies, including startup logos and
  the menu background. File-based story movies still play.
* `DSF_SKIP_MOVIES=1` disables movie playback for diagnostics. The launcher
  also uses this mode if FFmpeg is missing. The bridge supplies a short
  blank clip for file-based movies so the game can process its end-of-movie
  callback. It leaves the chapter scripts intact. Some sequences still
  require Enter to dismiss the cutscene.

## How frames reach the screen

* `draw.inc` records D3D9 state and indexed or immediate geometry, resolves
  constant table entries against the current effect, and sends batches over
  a local socket. Indexed draws use the same vertex range across as many
  as 16 streams, preserving each stream's offset and stride. `bridge.h`
  defines the fixed-width wire format. Rebuild both binaries together.
* `effect.inc` handles D3DX effect parameters and finds the first SM3 pass.
  `preshader.inc` evaluates FXLC expressions on each draw to supply derived
  constants for lighting, shadows, foliage and other effects.
  `sm3.hpp` translates its instructions to GLSL. `pipeline.hpp` binds vertex
  declarations, sampler state, constants and render targets. `renderer.cpp`
  uploads textures including DDS cube maps and half-float volumes, and
  handles SDL events, sprites, HUD drawing and presentation.
* `package_tag` supplies the missing MDXN reader for the global city package
  using the game's own resource constructor. Without this reader the global
  submodels never register and the regional model queue overflows.
* Each presentation returns keyboard and mouse state to the i386 process.
  DirectInput provides separate buffered keyboard and mouse events, including
  relative motion, buttons and wheel ticks. The bridge also provides keyboard
  messages and maps the SDL cursor to the game's 1280×720 coordinates.
* On a direct start in Shift, the 1.04 camera can stay at its initial level 7
  even after the game records level 2. The bridge restores that recorded
  level when the transition has settled. This brings back the city and
  selectable traffic. The renderer uses alpha blending for the Shift
  distortion pass because the shader already includes the scene color.
  The same pass compresses bright highlights before the 8-bit color
  target clips them. The strength of the glow is approximate.
* Color targets and depth-stencil surfaces have independent lifetimes.
  The renderer preserves the viewport and depth range across temporary
  blits, applies scissor rectangles and depth bias, and uploads authored
  mip levels for compressed textures when available.
* `find_files.inc` implements the directory search used by offline profile
  discovery. The search directory is separate from the install directory
  used to resolve game asset paths.

## Limitations

The bridge targets the installed Driver.exe build and offline play. It
uses a 1280×720 window, a simplified HDR resolve and a subset of D3D9.
Shadows, sky, reflections, some HUD elements and post-processing can
differ from the original. Some Win32 APIs and online services are stubbed.
Per-track movie volume controls and some DirectSound operations are stubbed.
The mixer can drop samples if the sound server falls behind. Tests with
isolated profiles loaded 22 progression starts across several builds.
These include nine introductory stages, the chapter starts for Chapters 1–7,
three Chapter 8 stages, the two epilogue stages and Free Drive. Tests selected
these starts in private copies of the game scripts. Keep movies enabled
for normal play.

Jumping to a chapter with a fresh profile can leave only New Game available
after restarting. The test used copies of an established profile and the
game's progression and autosave functions to prepare separate checkpoints.
With the original scripts restored, Story → Continue loaded Chapter 1,
Chapter 5, the second epilogue and Free Drive. A second Chapter 5 save
also resumed after a restart.

Starting from a copy of a normal save with the original scripts, a keyboard
run of Go for a Spin cleared all ten overtakes and the 10 m jump and reached
the showroom objective on Lombard Street. The profile remained byte-for-byte
identical from mission entry through the jump and the showroom drive.
After exiting there, Story → Continue returned to the Shift tutorial.
The mission script keeps its mid-mission retry data in memory. Keep the
session open to retain it. A separate Chapter 8 test reached the far end of
the first bridge and lost Jericho. These checks do not establish completion
of either mission or uninterrupted campaign progression.

## Testing

`DSF_CAPTURE=/tmp/dsf` writes a PPM every 300 presentations. Change that
interval with `DSF_CAPTURE_EVERY`. For regression
testing only, `DSF_TEST` accepts space-separated triples of start frame,
SDL key name and hold length in frames. Use underscores for spaces in
names like `Left_Shift`. It disables VSync through the last scheduled event.
With `DSF_TEST`, set `DSF_HIDDEN=1` to hide the window and `DSF_MUTE=1`
to silence the test. A working OpenGL display is still required. Set `DSF_CAPTURE_UNTIL`
to the last frame to capture. Replays operate
on the active profile, so use a separate test profile for menu automation.

Run the following commands in the game directory to exercise resource locks,
shader expressions, keyboard and mouse input, Shift camera recovery, profile
lookup, audio ring buffer wrapping and movie frame layout. The checkpoint
test uses a private temporary directory and checks complete writes, missing
blocks, truncated files and replacement while the old save is readable.
The Python test
checks save backups in a temporary directory and decodes samples from the installed
Chapter 9 movie and a dialogue clip. It checks stereo separation, timing,
seeking and transparency without opening an audio device.

```sh
gcc -m32 -static -nostdlib -ffreestanding -fno-stack-protector -fno-pic -no-pie -fno-builtin -O2 -o /tmp/dsf-resource-test native-port/test_resources.c
/tmp/dsf-resource-test
gcc -m32 -static -nostdlib -ffreestanding -fno-stack-protector -fno-pic -no-pie -fno-builtin -O2 -o /tmp/dsf-save-test native-port/test_checkpoints.c
/tmp/dsf-save-test
python3 native-port/test_movies.py
```

With a working OpenGL display, run the hidden renderer checks for depth
attachments, viewport state, clipping, vertex streams and texture levels.
The optional full movie check uses FFmpeg to decode every installed cinematic
and dialogue clip with the selected audio tracks and checks frame counts.
In-game synchronization and transitions require separate play tests.

```sh
g++ -std=c++17 -Wall -O2 native-port/test_renderer.cpp -o /tmp/dsf-test-renderer -lSDL2 -lGL
/tmp/dsf-test-renderer
DSF_TEST_ALL_MOVIES=1 python3 native-port/test_movies.py
```
