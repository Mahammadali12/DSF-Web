#!/bin/bash
# Run via setsid --fork --wait prlimit --as=3221225472 bash measure/build.sh
set -euxo pipefail
build=${DSF_BUILD_DIR:-.bench/src}
mkdir -p "$build"
# Reproduce against checked-in native code, leaving local experiments alone.
git archive HEAD native-port | tar -x -C "$build"
src="$build/native-port"
cp measure/timing.cpp "$src"
python3 - "$src/renderer.cpp" <<'PY'
import sys
from pathlib import Path
path = Path(sys.argv[1])
source = path.read_text()
def edit(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)
edit('static Input input;', '''static Input input;
extern void tick(unsigned, unsigned);
static unsigned draws;''')
edit('case DRAW:draw(', 'case DRAW:++draws;draw(')
edit('SDL_GL_SwapWindow(window);', '''tick(frame,draws);
    draws=0;
    if(frame==unsigned(atoi(getenv("STOP_FRAME"))))input.quit=1;
    SDL_GL_SwapWindow(window);''')
edit('frame%captureEvery==0', 'frame%captureEvery==0&&frame>=unsigned(atoi(getenv("FIRST_SHOT")))')
path.write_text(source)
PY
(cd "$src"; python3 gen_imports.py; gcc -m32 -static -nostdlib -ffreestanding -fno-stack-protector -fno-pic -no-pie -fno-builtin -O2 -o peloader peloader.c)
g++ -Wall -std=c++17 -O2 "$src"/{renderer,timing}.cpp -o "$src"/renderer -lSDL2 -lGL
if [[ -n "${WAITS:-}" ]]; then
    cp measure/waits.inc "$src"
    cd "$src"
    sed -i '/^static void setup_tls/i#include "waits.inc"
        /^void _start(void){/a\    leader=sys_gettid();
        /frame_number++;flip();/a\    wait_frame(frame_number);
        /^EXPORT(Sleep,void)/s/{/{WATCH("Sleep");/
        /^EXPORT(SwitchToThread,int)/s/{/{WATCH("yield");/
        /^EXPORT(WaitForSingleObject,u32)/s/{/{WATCH("single");/
        /^EXPORT(WaitForMultipleObjects,u32)/s/{/{WATCH("multiple");/
        /if(!__sync_bool_compare_and_swap(\&cs->LockCount,0,1)){/a\        WATCH("contended");
    ' peloader.c
    gcc -m32 -static -nostdlib -ffreestanding -fno-stack-protector -fno-pic -no-pie -fno-builtin -O2 \
        -DSTART_FRAME=2650 -DEND_FRAME=2800 -o peloader peloader.c
fi
