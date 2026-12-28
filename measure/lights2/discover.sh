#!/bin/bash
set -euo pipefail
root=$PWD
d=$root/.bench/lights2
(
    cd "$d/blind"
    [[ $(ls -A) = lights.exe ]]
    "$root/driver-wasm-port/.venv/bin/python" "$root/measure/full/blindpe.py" lights.exe >../predictions.json
)
sha256sum "$d/predictions.json" > "$d/predictions.sha256"
python3 measure/lights/score.py "$d" | tee "$d/score.txt"
sha256sum -c "$d/predictions.sha256"
