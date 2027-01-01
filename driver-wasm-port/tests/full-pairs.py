"""Run or resume AB, BA, AB with two verified full recompile modules.

Pass a directory below build/ containing the baseline full.json and full.wasm.
The current build/x86 provides B. Neither module is modified. A previous log
is reused only after the same Phase 1 checks and module comparison as a new run.
"""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
from statistics import median
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
phase = runpy.run_path(str(ROOT / 'tests/phase1.py'))
require = phase['require']


def capture(folder, output):
    sys.path.insert(0, str(ROOT / 'x86'))
    import serve
    for name in ('full.json', 'full.wasm'):
        serve.server.public['/build/x86/' + name] = str((folder / name).relative_to(ROOT))
    sys.argv = ['serve.py', '--full', '--test', 'phase1', '--port', '0',
                '--timeout', '900', '--out', str(output)]
    serve.main()


def module(folder):
    layout = json.loads((folder / 'full.json').read_text())
    digest = hashlib.sha256((folder / 'full.wasm').read_bytes()).hexdigest()
    require(layout.pop('whole') == digest, 'Stale full.json')
    return digest, layout


def series(args):
    folders = {'a': args.baseline, 'b': ROOT / 'build/x86'}
    modules = {key: module(folder) for key, folder in folders.items()}
    require(modules['a'][0] != modules['b'][0], 'Identical modules')
    require(modules['a'][1] == modules['b'][1], 'Different memory layout or PE')
    results = {'a': [], 'b': []}
    settings, ids = set(), set()
    previous = None
    for i, order in enumerate(('ab', 'ba', 'ab'), 1):
        for key in order:
            output = args.prefix.with_name(args.prefix.name + str(i) + key)
            log = output.with_suffix('.log')
            if not log.exists() and not args.report:
                require(not output.exists(), 'Stale directory')
                print('Starting', output, flush=True)
                with log.open('x') as stream:
                    subprocess.run([sys.executable, '-B', __file__, folders[key], output, '--capture'],
                                   check=True, stdout=stream, stderr=subprocess.STDOUT)
            records = [json.loads(s) for s in log.read_text().splitlines() if s.startswith('{')]
            def one(event):
                row, = [r for r in records if r['event'] == event]
                return row
            require(one('entry')['sha256'] == modules[key][0], 'Wrong Wasm')
            run = one('test')['run']
            require(run not in ids, 'Duplicate drive')
            ids.add(run)
            require(previous is None or previous < log.stat().st_mtime, 'Out-of-order logs')
            previous = log.stat().st_mtime
            stats, inputs = phase['chrome'](log, True)
            anchor = next(r['frame'] for r in records if r['event'] == 'pedal' and r['index'] == 0)
            settings.add((inputs, anchor, one('test')['silentOutput']))
            require(len(settings) == 1, 'Different seed, trace, GPU, fixture or playback')
            results[key].append(stats)
            print(output, modules[key][0], one('throttle')['power'], one('finished')['power'], flush=True)
    for metric in ('guestMs', 'wallMs', 'pageEntries'):
        for index, label in enumerate(('median', 'p95')):
            a, b = [[s[metric][index] for s in group] for group in results.values()]
            print(metric, label, 'A / B', median(a), median(b), 'change %',
                  100 * (median(b) / median(a) - 1), 'paired changes %',
                  [round(100 * (y / x - 1), 3) for x, y in zip(a, b)])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('prefix', type=Path)
    parser.add_argument('--report', action='store_true', help='Read existing captures only')
    parser.add_argument('--capture', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    args.baseline = args.baseline.resolve()
    args.baseline.relative_to(ROOT / 'build')
    require(not args.prefix.suffix, 'Use a prefix without a suffix')
    if args.capture:
        capture(args.baseline, args.prefix)
    else:
        series(args)
