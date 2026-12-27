#!/bin/bash
# Build both standalone suites from source before comparing the new fast path.
set -euo pipefail
bash measure/pe/speed.sh
python3 measure/pe/check.py
bash measure/x87/modes.sh
python3 measure/x87/single.py
