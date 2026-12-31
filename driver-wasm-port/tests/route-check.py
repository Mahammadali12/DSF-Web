"""Compare simultaneous minimap road masks on drives with the same pedal anchor."""
from itertools import combinations
import json
from pathlib import Path
from statistics import median
import sys
from PIL import Image

folders=list(map(Path,sys.argv[1:]))
if len(folders)!=3:raise ValueError('Supply three drive folders')
def anchor(folder):
    rows=[json.loads(line) for line in folder.with_suffix('.log').open() if '"event": "pedal"' in line]
    return next(r['frame'] for r in rows if r['index']==0)
start,={anchor(folder) for folder in folders}
indices=range((start+239)//60*60,start+1181,60)
def road(folder,n):
    with Image.open(folder/f'{n}.png') as pic:
        if pic.size!=(960,540):raise ValueError('Wrong viewport')
        # White road grid in the fixed central area, including the player marker.
        area=pic.crop((441,37,520,103)).convert('L')
        return {i for i,v in enumerate(area.tobytes()) if v>219}
masks={(folder,n):road(folder,n) for folder in folders for n in indices}
print('Pedal anchor',start,'samples',len(indices))
for i,j in combinations(folders,2):
    def score(n,k):
        a,b=masks[i,n],masks[j,k]
        return len(a & b)/len(a | b)
    ratios=[score(n,n) for n in indices]
    closest=sum(max(indices,key=lambda k:score(n,k))==n for n in indices)
    print(i.name,j.name,'same-index nearest',closest,'IoU min/median/max',min(ratios),median(ratios),max(ratios))
