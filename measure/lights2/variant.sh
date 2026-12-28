#!/bin/bash
# Start a new measured variant without replacing earlier runs or the PE.
set -euo pipefail
: "${BUILD:?supply a fresh variant directory name}"
old=.bench/lights2
d=.bench/$BUILD
mkdir "$d"
mkdir "$d"/{web,blind,timed}
cp "$old"/{original.exe,original.bin,window.lib,window.dll,kernel.lib,support.o,flags,iat.inc,image.inc,score.txt,watch} "$d/"
cp "$old"/web/direct.{wasm,js} "$d/web/"
cp "$old"/blind/lights.exe "$d/blind/"
cp "$old"/timed/{window.dll,original.exe} "$d/timed/"
ln -s ../lights2/upstream "$d/upstream"
ln -s ../lights2/sys "$d/sys"
export MODES=fast
bash measure/lights2/generate.sh | tee "$d/generate.log"
bash measure/lights2/web.sh | tee "$d/web.log"
if [[ -z ${PE_COUNT:-}${PE_SAMPLE:-} ]]; then
    bash measure/lights2/native.sh
    cp "$d/fast.exe" "$d/timed/"
fi
