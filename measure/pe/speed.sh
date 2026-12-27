#!/bin/bash
set -euo pipefail
d=.bench/pe
bash measure/pe/makepe.sh
bash measure/pe/generate.sh
for opt in '' --source; do
    setsid --fork --wait prlimit --as=3221225472 python3 measure/pe/build.py $opt
done
for mode in hardware after; do
    setsid --fork --wait prlimit --as=3221225472 driver-wasm-port/.venv/bin/python measure/x87/build.py "$mode" --modes
done
python3 -u measure/pe/speed.py 2>"$d/integrate.log" | tee "$d/speed.log"
cat "$d/integrate.log"
python3 measure/pe/profile.py
