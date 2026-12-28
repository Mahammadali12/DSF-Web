#!/bin/bash
set -euo pipefail
: "${BUILD:?supply the measured variant name}"
# Recompile the same generated units for counters or sampling. Do not
# overwrite a measured executable or regenerate it with later changes.
d=.bench/$BUILD
v=$d-${1:?counts or profile}
mkdir "$v"
mkdir "$v/web"
cp -r "$d"/{fast,flags,score.txt,blind,original.bin,iat.inc,image.inc} "$v/"
ln -s ../lights2/upstream "$v/upstream"
export BUILD="${v#.bench/}" MODES=fast
case $1 in
    counts) export PE_COUNT=1 ;;
    profile) export PE_SAMPLE=1 ;;
    *) exit 2 ;;
esac
bash measure/lights2/web.sh
