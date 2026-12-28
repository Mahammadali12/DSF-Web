#!/bin/bash
set -euo pipefail
ulimit -v 2400000
repo=$PWD
src=$repo/measure/xaos
cd .bench/xaos
top=$(mktemp -d /tmp/xaos-XXXXXXXX)
ln -s "$PWD" "$top/work"
cd "$top/work"
export PATH="$PWD/tool/usr/bin:$PATH" LD_LIBRARY_PATH="$PWD/tool/usr/lib/x86_64-linux-gnu"
target=i686-w64-mingw32
for name in windres ar ranlib; do ln -sfn "$target-$name" "tool/usr/bin/$name"; done
ln -sfn "$target-gcc-posix" tool/usr/bin/$target-gcc
cc=$target-gcc
export CC=$cc
mkdir -p blind oracle
if [[ ! -d source ]]; then
    echo "1bc357b81deb1109e8178de918823fe3512d7ae0d05a4f196400853e9653e012  ../shortlist2/release-3.7.tar.gz" | sha256sum -c -
    mkdir source
    tar xzf ../shortlist2/release-3.7.tar.gz -C source --strip-components=1
fi
cd source
export CFLAGS='-O2 -march=i686 -mno-sse -mno-sse2 -mno-mmx -mfpmath=387 -fno-fast-math -fcommon -std=gnu99 -fgnu89-inline'
if [[ ! -f src/Makefile ]]; then
    bash configure --host=$target --disable-nls --with-x11-driver=no --with-gtk-driver=no --with-win32-driver=yes --with-pthread=yes --with-long-double=yes --with-png=no --with-sffe=no --with-gsl=no
fi
grep -E '^#define (HAVE_LONG_DOUBLE|USE_PTHREAD|WIN32_DRIVER)' src/include/aconfig.h
mkdir -p src/lib bin
cp "$src/replay.c" src/ui/replay.c
tar xOf ../../shortlist2/release-3.7.tar.gz XaoS-release-3.7/src/ui/ui.c >src/ui/ui.c
  sed -i '0,/xth_init (defthreads);/s//&\n    if (getenv ("XAOS_BENCH")) { extern int bench(void); exit_xaos(bench()); }/' src/ui/ui.c
cd src
for unit in filter engine ui-hlp ui util ui/ui-drv/win32; do
    if [[ $unit == ui/ui-drv/win32 ]]; then
        (cd "$unit"; "$target-windres" --preprocessor="$target-gcc" --preprocessor-arg=-E --preprocessor-arg=-xc-header --preprocessor-arg=-DRC_INVOKED xaos.rc -O coff -o xaos.res)
    fi
    make -j2 -C "$unit" all
done
make -C ui replay.o
$cc -mwindows -o ../bin/xaos.exe -Wl,--no-insert-timestamp,-Map,../../oracle/xaos.map ui/replay.o ui/ui-drv/win32/{ui_win32.o,xaos.res} -Wl,--start-group lib/*.a -Wl,--end-group -lgdi32 -luser32 -lversion -lmingwex -lpthread
$target-strip --strip-all ../bin/xaos.exe -o ../../blind/xaos.exe
cd ../..
cp tool/usr/i686-w64-mingw32/lib/libwinpthread-1.dll .
$target-nm -n source/bin/xaos.exe >oracle/nm.txt
sha256sum blind/xaos.exe libwinpthread-1.dll
