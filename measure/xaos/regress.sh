#!/bin/bash
set -euo pipefail
export BUILD=lights2-xaos-$1
d=.bench/$BUILD
py=driver-wasm-port/.venv/bin/python
$py measure/full/test_blindpe.py
$py measure/full/test_pelayout.py
setsid --fork --wait prlimit --as=6442450944 bash measure/lights2/variant.sh
sha256sum "$d"/{timed/fast.exe,web/fast.wasm}
PYTHONPATH=measure/lights2 python3 -u -c "from check import check; check('fast','native'); check('fast','browser')"
python3 -u measure/lights2/trials.py
python3 measure/lights2/report.py
