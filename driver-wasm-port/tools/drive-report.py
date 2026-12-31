"""Audit contiguous browser submissions. Inspect the screenshots for motion separately."""
import argparse
import csv
import json
import math
from pathlib import Path

from PIL import Image, ImageChops


def p95(samples):
    return sorted(samples)[math.ceil(.95*len(samples))-1]


def report(run):
    cfg = json.loads((run/'settings.json').read_text())
    start = cfg['begin']
    if not start:
        raise ValueError(f'{run}: set DSF_BEGIN when recording a timed drive')
    with (run/'frames.tsv').open() as f:
        rows = list(csv.DictReader(f, delimiter='\t'))[start-1:]
    start=cfg.get('offset',start)
    if len(rows) < 2 or any(int(r['frame']) != i for i,r in enumerate(rows,start)):
        raise ValueError(f'{run}: missing frames')
    stamps = [float(r['time_ms']) for r in rows]
    times = [b-a for a,b in zip(stamps,stamps[1:])]
    if not all(math.isfinite(t) and t > 0 for t in times):
        raise ValueError('invalid timestamps')
    durations = [float(r['cpu_ms']) for r in rows[1:]]
    draws = [int(r['draws']) for r in rows[1:]]
    volume = [int(r['bytes']) for r in rows[1:]]
    elapsed = stamps[-1]-stamps[0]
    last = int(rows[-1]['frame'])
    print(f'{run} ({start},{last}] frames={len(times)} duration_s={elapsed/1000:.3f} '
          f'fps={1000*len(times)/elapsed:.3f} p95_ms={p95(times):.3f} '
          f'cpu_p95_ms={p95(durations):.3f} max_ms={max(times):.3f} '
          f'draws_mean={sum(draws)/len(draws):.2f} bytes_mean={sum(volume)/len(volume):.0f}')
    every=cfg['every']
    if not every:
        raise ValueError('need DSF_CAPTURE_EVERY to verify resolution')
    shots=range((start+every-1)//every*every,last+1,every)
    previous=None
    static=longest=hud=0
    for frame in shots:
        with Image.open(run/f'{frame}.png') as img:
            if img.size!=(960,540):
                raise ValueError('wrong resolution')
            # The durability bar can disappear after damage. Check for the
            # high-contrast lettering in the MPH field instead.
            mph=img.crop((861,453,885,467)).convert('L').load()
            hud+=sum(abs(mph[x,y]-mph[x+1,y]) for x in range(23) for y in range(14))>4000
            area=img.crop((426,34,533,95)).convert('L')
            if previous:
                delta=sum(ImageChops.difference(previous,area).histogram()[30:])
                static=static+1 if delta<900 else 0
                longest=max(longest,static)
            previous=area
    print('960x540 screenshots',len(shots),'MPH contrast samples',hud,
          'longest low-motion sequence (intervals)',longest)
    timing = elapsed>=300000 and len(times)>=9000 and p95(times)<=33.3 and min(draws)>0
    motion = len(shots)>1 and hud>=len(shots)*.9 and longest<3
    print('timing', 'PASS' if timing else 'FAIL', 'motion screen', 'PASS' if motion else 'FAIL')
    return timing and motion


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs', type=Path, nargs='+')
    args=parser.parse_args()
    results=[report(run) for run in args.runs]
    raise SystemExit(int(not all(results)))
