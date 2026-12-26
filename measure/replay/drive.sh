#!/bin/bash
set -eu
ulimit -c 0
export DRIVE_KEYS="1050 Return 8 1250 Return 8 1550 Return 8 2540 Left_Shift 12 2670 Up 290 3750 Return 10 4210 W 48 4260 A 24 4300 Left_Shift 11 4360 Return 12 5010 Up 1800"
TRACE_FIRST=5050 TRACE_LAST=5500 python3 measure/run.py "$1"
