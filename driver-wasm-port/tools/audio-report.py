"""Summarize the Web Audio worklet counters in captured launcher logs."""
import argparse
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('logs', nargs='+', type=Path)
args = parser.parse_args()
passed = True
for path in args.logs:
    data = path.read_text(errors='replace')
    device = next(line for line in data.splitlines() if line.startswith('[browser] ANGLE'))
    blocks = [tuple(map(int,row)) for row in re.findall(
        r'audio stream=0 frames=(\d+) peak=(\d+) queued=(\d+) totalUnderruns=(\d+)', data)]
    if not blocks:
        raise ValueError(f'{path} has no ten-second worklet blocks')
    frames,peaks,queues,underruns = zip(*blocks)
    gaps = data.count('audio underrun 0')
    errors = sum(data.count(msg) for msg in ('GL error','link failed','Traceback','frame mismatch'))
    print(path, device)
    print(f'Wwise seconds={sum(frames)/48000:.3f} peak={max(peaks)} min_queued={min(queues)} '
          f'underruns={gaps} renderer_errors={errors} input_scripts={data.count("[input]")}')
    passed &= (not gaps and not errors and not max(underruns) and max(peaks)>0
               and sum(frames)>=300*48000 and 'audio playing 0 at 48000 Hz' in data
               and 'SwiftShader' not in device and 'llvmpipe' not in device)
raise SystemExit(int(not passed))
