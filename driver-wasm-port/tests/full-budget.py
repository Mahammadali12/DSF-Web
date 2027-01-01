"""Assess guest-time scenarios from a full-build baseline and a sampled drive.

Uses the unmodified phase1 validation on both logs. Percentiles are ranked
over all intervals, never summed across threads or subtracted across stages.
"""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re
import runpy
from statistics import mean, median

report = runpy.run_path(str(Path(__file__).with_name('thread-report.py')))
require = report['require']
LIMIT = 66


def p95(values):
    require(len(values) == 1000, 'Need all 1000 intervals')
    return sorted(values)[949]


def category(name):
    # Exclusive self samples. Glue includes real stack/return checks. A page
    # may include both dispatch and inlined arithmetic, even with one owner.
    if name in ('invoke', 'execute', 'tail', 'popret', 'run') or re.fullmatch(r'guestThread\d+', name):
        return 'glue'
    if re.fullmatch(r'slow\d+', name):
        return 'fallback'
    if re.fullmatch(r'page\d+', name):
        return 'page'
    if re.fullmatch(r'(body|enter)\d+', name):
        return 'translated'
    if re.fullmatch(r'op\d+', name):
        return 'instruction'
    if name.startswith('fx_') or name.endswith('87'):
        return 'x87'
    return 'other'


def signature(path):
    keys = {}
    with path.open() as stream:
        for line in stream:
            if not line.startswith('{'):
                continue
            event = json.loads(line)
            kind = event['event']
            if kind == 'entry':
                keys['wasm'] = event['sha256']
            if kind == 'throttle':
                print(path.stem, event['power'])
            if kind == 'pedal' and event['index'] == 0:
                keys['anchor'] = event['frame']
            if kind == 'threads' and 'starts' not in keys:
                print('Thread starts', {t: hex(pc) for t, _, pc, *_ in event['tasks'] if t in (2, 3)})
                keys['starts'] = True
    return keys['wasm'], keys['anchor']


def read_frames(log):
    with (log.with_suffix('') / 'phase1.tsv').open() as stream:
        return {int(row['frame']): float(row['guestMs']) for row in csv.DictReader(stream, delimiter='\t')}


def tail(frames):
    return set(sorted(frames, key=frames.get)[-50:])


def scenarios(times, removed, hot, fallback, x87, pages):
    # Each hypothetical saving is subtracted once per frame and thread.
    after = Counter({t: ms - removed[t] for t, ms in times.items()})
    require(all(ms >= -1e-6 for ms in after.values()), 'Invalid savings')
    total = sum(after.values())
    require(all(0 <= hot[t] <= ms + 1e-6 for t, ms in after.items()), 'Hot work overlaps glue')
    return {
        'measured': sum(times.values()),
        'ideal overlap 2+3': sum(times.values()) - min(times[2], times[3]),
        'ideal overlap all': max(times.values()),
        'zero glue': total,
        'zero glue and fallback': total - sum(fallback.values()),
        'zero glue and x87 helpers': total - sum(x87.values()),
        'only pages and unsampled time remain': sum(pages.values()),
        'zero glue and top ten': total - sum(hot.values()),
        'zero glue and ideal overlap 2+3': total - min(after[2], after[3]),
        'zero glue and ideal overlap all': max(after.values()),
        'zero glue and top ten and ideal overlap all': max(v - hot[t] for t, v in after.items()),
    }


def main(baseline, profile):
    require(signature(baseline) == signature(profile), 'Different Wasm or pedal anchor')
    stats, inputs = report['phase1']['chrome'](baseline, True)
    samples = defaultdict(Counter)
    agreement = Counter()

    def collect(frame, tid, name, owner, match):
        samples[frame, tid][name, owner] += 1
        agreement[frame, tid] += match

    rows, observed = report['read'](profile, full=True, budget=collect)
    require(inputs == observed, 'Seed, fixture, renderer or pedals differ')
    base, drive = map(read_frames, (baseline, profile))
    require(base.keys() == drive.keys(), 'Mismatched interval indices')
    slow = tail(drive)
    print('Guest tail overlap with baseline / with wall tail (of 50)',
          len(slow & tail(base)), sum(row['slow'] for row in rows if row['frame'] in slow))
    print('Baseline p95, required speedup, required saving %',
          p95(base.values()), p95(base.values()) / LIMIT, 100 * (1 - LIMIT / p95(base.values())))
    tids = sorted(int(k[2:]) for k in rows[-1] if k.startswith('ms'))
    owners, names, matches, top = defaultdict(Counter), defaultdict(Counter), Counter(), Counter()
    for (n, tid), counts in samples.items():
        if n in slow:
            matches[tid] += agreement[n, tid]
            for (name, owner), count in counts.items():
                names[tid][name] += count
                if category(name) != 'glue' and owner:
                    owners[tid][owner] += count
                    if re.fullmatch('[0-9a-f]{8}', owner):
                        top[owner] += count
    targets = dict(top.most_common(10))
    print('Ten leading single owners by tail samples, excluding glue', targets)
    costs, by_thread = Counter(), defaultdict(Counter)
    model = defaultdict(list)
    uncovered = 0
    for row in rows:
        n = row['frame']
        times = Counter({t: row.get(f'ms{t}', 0) for t in tids})
        require(abs(sum(times.values()) - drive[n]) < .001, 'Thread times do not reconcile')
        glue, hot, fallback, x87, pages = (Counter() for _ in range(5))
        for t, ms in times.items():
            counts = samples[n, t]
            # Charge uncovered thread intervals in full, including profile
            # gaps. Within a sampled thread, apportion its timer by self hits.
            parts = Counter()
            if not counts:
                parts['unsampled'] = ms
                uncovered += ms
            else:
                unit = ms / counts.total()
                for (name, owner), hits in counts.items():
                    kind = category(name)
                    parts[kind] += hits * unit
                    if kind != 'glue' and owner in targets:
                        hot[t] += hits * unit
            glue[t], fallback[t] = parts['glue'], parts['fallback']
            x87[t], pages[t] = parts['x87'], parts['page'] + parts['unsampled']
            if n in slow:
                costs.update(parts)
                by_thread[t].update(parts)
        for key, value in scenarios(times, glue, hot, fallback, x87, pages).items():
            model[key].append(value)
    require(abs(costs.total() - sum(drive[n] for n in slow)) < .05, 'Incomplete tail accounting')
    print('Labeled samples, guest ms without samples / total',
          sum(c.total() for c in samples.values()), round(uncovered, 3), round(sum(drive.values()), 3))
    print('Tail scheduler agreement', matches.total(), '/', sum(c.total() for c in names.values()))
    print('Guest tail mean ms', costs.total() / 50, 'by category',
          {k: (round(v / 50, 3), round(100 * v / costs.total(), 2)) for k, v in costs.most_common()})
    overlap = [min(r['ms2'], r['ms3']) for r in rows if r['frame'] in slow]
    print('Tail intervals with >=1 ms on both 2 and 3, mean ideal overlap ms',
          sum(ms >= 1 for ms in overlap), round(mean(overlap), 3))
    print('Largest thread by tail interval', Counter(
        max(tids, key=lambda t: r.get(f'ms{t}', 0)) for r in rows if r['frame'] in slow))
    for t in tids:
        total = names[t].total()
        if t in (2, 3):
            require(total > 100 and matches[t] > .9 * total, 'Weak guest-tail attribution')
        if by_thread[t].total() < .5:
            continue
        other = mean(r.get(f'ms{t}', 0) for r in rows if r['frame'] not in slow)
        print(t, 'mean ms other / slow', round(other, 3), round(by_thread[t].total() / 50, 3),
              'agreement', matches[t], '/', total, 'leading self', names[t].most_common(6),
              'leading owner sets', owners[t].most_common(6))
    print('Scenario | median | p95 | baseline-scaled sensitivity | further factor required')
    for label, times in model.items():
        scaled = stats['guestMs'][1] * p95(times) / p95(model['measured'])
        print(label, *(round(x, 3) for x in (median(times), p95(times), scaled, scaled / LIMIT)), sep=' | ')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('baseline', type=Path)
    cli.add_argument('profile', type=Path)
    main(**vars(cli.parse_args()))
