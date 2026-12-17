# Driver San Francisco native Linux bridge

Experimental offline bridge for running the installed 32-bit game on x86-64 Linux.
It uses a freestanding i386 process and an SDL2/OpenGL renderer. Wine is not required.

This repository contains source code only. Place the `native-port` directory next to
your own installed `Driver.exe` and game data. Run these commands from the directory
containing `Driver.exe`. Install FFmpeg for in-game cinematics and `paplay` or
`aplay` for sound.

```sh
./native-port/build_peloader.sh
python3 native-port/play.py
```

See [build requirements, controls and limitations](native-port/README-PELOADER.md).
