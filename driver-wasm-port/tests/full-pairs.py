"""Run or resume AB, BA, AB with two verified full recompile modules.

Pass a directory below build/ containing the baseline full.json and full.wasm.
The current build/x86 provides B unless --candidate points to an archived
build below build/. Neither module is modified. A previous log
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
    folders = {'a': args.baseline, 'b': args.candidate}
    modules = {key: module(folder) for key, folder in folders.items()}
    require(modules['a'][0] != modules['b'][0], 'Identical modules')
    require(modules['a'][1] == modules['b'][1], 'Different memory layout or PE')
    results = {'a': [], 'b': []}
    settings, ids = set(), set()
    previous = None
    stable = []
    policy = None
    for i in range(1, args.pairs + 1):
        order = 'ab' if i % 2 else 'ba'
        power = set()
        for key in order:
            output = args.prefix.with_name(args.prefix.name + str(i) + key)
            log = output.with_suffix('.log')
            monitor = output.with_suffix('.jsonl')
            if not log.exists() and not args.report:
                require(not output.exists(), 'Stale directory')
                print('Starting', output, flush=True)
                command = [sys.executable, '-B', __file__, folders[key], output, '--capture']
                if args.ac:
                    command[:0] = [sys.executable, '-B', ROOT/'tests/stable-ac.py', monitor]
                with log.open('x') as stream:
                    subprocess.run(command, check=True, stdout=stream, stderr=subprocess.STDOUT)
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
            if args.ac:
                samples = [json.loads(s) for s in monitor.read_text().splitlines()]
                stamps = [r.pop('time') for r in samples]
                require(len(stamps)>1 and stamps==sorted(stamps), 'Missing mains timeline')
                gap = max(b-a for a,b in zip(stamps,stamps[1:]))
                last = log.stat().st_mtime
                elapsed = max(r['time'] for r in records if r['event']=='frame') / 1000
                require(gap < 2 and stamps[-1]-stamps[0] >= elapsed, 'Incomplete mains sampling')
                require(stamps[0] <= last <= stamps[-1]+1 and last > stamps[-1]-10, 'Unrelated mains log')
                policy = policy or samples[0]
                require(policy['online'] and all(p==policy for p in samples), 'Power or CPU policy changed')
                print('AC', len(samples), 'samples, maximum gap', round(gap,3), policy)
            anchor = next(r['frame'] for r in records if r['event'] == 'pedal' and r['index'] == 0)
            settings.add((inputs, anchor, one('test')['silentOutput']))
            require(len(settings) == 1, 'Different seed, trace, GPU, fixture or playback')
            results[key].append(stats)
            for event in ('test', 'throttle', 'finished'):
                state = one(event)['power']
                power.add(tuple(sorted((k, v) for k, v in state.items() if not k.endswith('Percent')
                                       and not (args.ac and k.endswith('Status')))))
            print(output, modules[key][0], one('throttle')['power'], one('finished')['power'], flush=True)
        if len(power) == 1:
            stable.append(i - 1)
        else:
            print('Power changed within pair', i, sorted(power))
    print('Pairs with matching recorded power states', [i + 1 for i in stable])
    for metric in ('guestMs', 'wallMs', 'pageEntries'):
        for index, label in enumerate(('median', 'p95')):
            a, b = [[s[metric][index] for s in group] for group in results.values()]
            print(metric, label, 'A / B', median(a), median(b), 'change %',
                  100 * (median(b) / median(a) - 1), 'paired changes %',
                  [round(100 * (y / x - 1), 3) for x, y in zip(a, b)])
            if stable:
                print('Matching power only', metric, label, 'median paired change %',
                      median(100 * (b[j] / a[j] - 1) for j in stable))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('prefix', type=Path)
    parser.add_argument('--candidate', type=Path, default=ROOT / 'build/x86',
                        help='Directory below build/ containing the candidate full.json and full.wasm')
    parser.add_argument('--pairs', type=int, choices=(3, 4), default=3,
                        help='Append a fourth BA pair to check a power change')
    parser.add_argument('--report', action='store_true', help='Read existing captures only')
    parser.add_argument('--ac', action='store_true', help='Require continuous mains and stable CPU policy')
    parser.add_argument('--capture', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    args.baseline = args.baseline.resolve()
    args.baseline.relative_to(ROOT / 'build')
    args.candidate = args.candidate.resolve()
    args.candidate.relative_to(ROOT / 'build')
    require(not args.prefix.suffix, 'Use a prefix without a suffix')
    if args.capture:
        capture(args.baseline, args.prefix)
    else:
        series(args)
