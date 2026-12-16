# Driver San Francisco native Linux bridge

Experimental offline bridge for running the installed 32-bit game on x86-64 Linux.
It uses a freestanding i386 process and an SDL2/OpenGL renderer. Wine is not required.

This repository contains source code only. Place the `native-port` directory next to
your own installed `Driver.exe` and game data. Build and run from that directory's parent.

```sh
./native-port/build_peloader.sh
python3 native-port/play.py
```

See [build requirements, controls and limitations](native-port/README-PELOADER.md).
