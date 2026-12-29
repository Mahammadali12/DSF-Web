"""Validate an explicit 1280x720 driving interval. Inspect screenshots for actual motion."""
import argparse
import csv
import math
from pathlib import Path

from PIL import Image

def check(run, start, end):
    lines = (run/'run.log').read_text().splitlines()
    gl = next(line for line in lines if line.startswith('[gl]'))
    print(run, gl, 'exit', lines[-1])
    with (run/'frames.tsv').open() as f:
        rows = list(csv.DictReader(f, delimiter='\t'))[start-1:end]
    if [int(row['frame']) for row in rows] != list(range(start, end+1)):
        raise ValueError(f'{run}: incomplete interval')
    hz = int(rows[0]['frequency'])
    times = [(int(b['ticks'])-int(a['ticks']))*1000/hz for a,b in zip(rows, rows[1:])]
    draws = [int(row['draws']) for row in rows[1:]]
    # The orange speed HUD bar is missing in the Shift selector. Screenshots
    # still need review for actual movement and transitions during the run.
    hud = []
    for frame in range(start, end+1, 50):
        with Image.open(run/f'shot-{frame}.ppm') as img:
            if img.size != (1280,720):
                raise ValueError(f'{run}: wrong resolution')
            pixels = img.crop((978,635,1175,650))
            signal = sum(r>205 and 105<g<200 and b<60 for r,g,b in pixels.getdata())
            hud.append(signal)
            img.save(run/f'drive-{frame}.png')
    print('HUD samples', hud)
    fps = len(times)*1000/sum(times)
    print(f'({start},{end}] frames={len(times)} fps={fps:.3f} '
          f'p95_ms={sorted(times)[math.ceil(.95*len(times))-1]:.3f} '
          f'draws_min={min(draws)} draws_mean={sum(draws)/len(draws):.2f}')
    return (min(hud)>500 and len(times) >= 300 and min(times)>0 and min(draws)>=1000 and fps>=50
            and lines[-1]=='0' and 'Intel' in gl
            and not any(s in gl.lower() for s in ('llvmpipe','swrast','softpipe')))

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs', type=Path, nargs='+')
    parser.add_argument('--start', type=int, default=5100)
    parser.add_argument('--end', type=int, default=5400)
    args = parser.parse_args()
    passed = [check(d, args.start, args.end) for d in args.runs]
    raise SystemExit(int(not all(passed)))
