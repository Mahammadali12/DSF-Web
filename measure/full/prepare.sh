#!/bin/bash
# Restore the same pinned MIT files and assemble a local multilib sysroot.
# No packages installed on the host.
set -euo pipefail
mkdir -p .bench/mit .bench/4b/sys
git -C .bench/nfsu2-web archive 9e0230212776f6c9a4d0db30c1963e9730138553 tools/lift.py tools/split_reloc.py runtime/cpu.h LICENSE | tar xf - -C .bench/mit
cmp .bench/mit/LICENSE measure/replay/LICENSE.nfsu2-web
: >.bench/mit/tools/retpast.txt
: >.bench/mit/runtime/splitscreen_mem.h
cd .bench/4b/sys
if ! test -f usr/lib/libc.a || ! test -f usr/lib/libm.a; then
  dnf --repo=fedora --repo=updates download glibc-static.i686 glibc-devel.i686 glibc.i686
  for r in glibc*.i686.rpm; do rpm2cpio "$r" | cpio -id --quiet; done
fi
