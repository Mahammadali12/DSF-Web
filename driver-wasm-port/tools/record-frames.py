"""Build and record a local DGL trace, or test the native renderer at 1280x720."""
import argparse
import os
from pathlib import Path
import subprocess

keys = ('1050 Return 8 1250 Return 8 1550 Return 8 2540 Left_Shift 12 2670 Up 290 '
        '3750 Return 10 4210 W 49 4261 Left_Shift 10 4360 Return 12 4900 Up 1800')
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('name', help='new directory below .bench')
parser.add_argument('--native', action='store_true', help='only collect native timings and screenshots')
parser.add_argument('--keys', default=keys)
parser.add_argument('--first', type=int, default=5050)
parser.add_argument('--last', type=int, default=5500)
args = parser.parse_args()
if not 1 < args.first <= args.last - 299:
    parser.error('need at least 300 frames after startup')
os.chdir(Path(__file__).resolve().parents[2])
out = Path('.bench') / args.name
if out.exists() or not out.resolve().is_relative_to(Path('.bench').resolve()):
    parser.error('choose a new directory under .bench')
out.parent.mkdir(parents=True,exist_ok=True)
env = dict(os.environ, DSF_BUILD_DIR=str(out)+'-build', TRACE_FIRST=str(args.first),
           TRACE_LAST=str(args.last), DRIVE_KEYS=args.keys, NO_VSYNC='1')
subprocess.run(['bash','measure/build.sh' if args.native else 'measure/replay/capture.sh'],
               env=env,check=True)
subprocess.run(['python3','measure/run.py',args.name],env=env,check=True)
if (out/'run.log').read_text().splitlines()[-1] != '0':
    raise SystemExit(f'game failed, see {out}/run.log')
