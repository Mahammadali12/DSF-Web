#!/bin/bash
set -eu
export PYTHONPATH=.bench/deps:.bench/mit/tools X87PC=1
cmp .bench/mit/LICENSE measure/replay/LICENSE.nfsu2-web
d=.bench/4b/$1
mkdir -p "$d"
cc -O2 measure/sites/profile.c -o "$d/profile"
taskset -c 3 "$d/profile" > "$d/cpu_profile.h"
/usr/bin/time -f 'elapsed=%e peak_KiB=%M' -o "$d/gentime" driver-wasm-port/.venv/bin/python measure/full/emit.py "$d" >"$d/gen.log"
if [[ $1 != sample* ]]; then
  /usr/bin/time -f "elapsed=%e peak_KiB=%M" -o "$d/fusetime" driver-wasm-port/.venv/bin/python measure/full/fuse.py "$d" >"$d/fuse.log"
  cat "$d/fuse.log" "$d/fusetime"
fi
tail -1 "$d/gen.log"
cat "$d/gentime"
driver-wasm-port/.venv/bin/python measure/full/probes.py "$d"
