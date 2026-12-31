"""Measure the sole commit between the two Phase 0 browser worker revisions."""
from pathlib import Path
import runpy
import sys

pairs=runpy.run_path(str(Path(__file__).with_name('phase0-pairs.py')))
git=pairs['git']
revs=pairs['REVS']
mid=git('rev-list','--bisect',revs['after'],'^'+revs['before']).decode().strip()
if mid!='65e03816a02477d9b5a456f9146c47b6ede60b40':
    raise ValueError(mid)
git('diff','--exit-code',revs['before'],mid,'--','driver-wasm-port/worker',
    'driver-wasm-port/runtime','driver-wasm-port/renderer','driver-wasm-port/html',
    'driver-wasm-port/tests/free-drive.mjs')
revs['midpoint']=mid
folder=Path(sys.argv[1]).resolve()
if folder.exists():
    raise FileExistsError(folder)
pairs['run_one']('midpoint',folder)
