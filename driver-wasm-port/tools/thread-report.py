"""Compare native process task counters across complete 300-frame windows."""
import json
import os
from pathlib import Path
import sys

for name in sys.argv[1:]:
    run=Path(name)
    first=json.loads((run/'settings.json').read_text())['begin']
    readings=[json.loads(row) for row in (run/'threads.jsonl').read_text().splitlines()]
    frames=[r for r in readings if r[0]>=first]
    start,_,before=frames[0]
    end,_,after=frames[-1]
    if end==start:
        raise ValueError('Need at least two counter snapshots during driving')
    print(name,start,end,'TID CPU ms/frame')
    for tid in sorted(before.keys() | after.keys()):
        if tid in before and tid in after:
            print(tid, (after[tid]-before[tid])*1000/os.sysconf('SC_CLK_TCK')/(end-start))
        else:
            print(tid,'incomplete')
