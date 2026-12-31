"""Check the paired Phase 0 receipts and count only driving Presents."""
from pathlib import Path
import json
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else '.bench/bn')

def events(name):
    return [json.loads(line) for line in (root / (name + '.log')).read_text().splitlines()
            if line.startswith('{')]

def receipt(rows, event):
    row, = [r for r in rows if r['event'] == event]
    return row

def check_drive(label):
    rows = events('phase0-' + label)
    test = receipt(rows, 'test')
    assert test['mode'] == 'free' and not any(test[k] for k in ('lowDetail', 'mute', 'instrumented'))
    assert not any(r['event'] in ('error', 'glError') for r in rows)
    renderer = receipt(rows, 'renderer')
    assert renderer['shared'] and (renderer['width'], renderer['height']) == (960, 540)
    assert receipt(rows, 'audioOutput')['connected']
    first = receipt(rows, 'throttle')['frame']
    last = receipt(rows, 'finished')['frame']
    frames = [r for r in rows if r['event'] == 'frame' and r['frame'] >= first]
    assert len(frames) == 120 and all(f['driving'] for f in frames)
    assert sorted(f['frame'] for f in frames) == list(range(first, last + 1))
    print(label, len(frames), 'distinct driving Presents', first, last)
    return renderer['device'], receipt(rows, 'seed')['hash'], receipt(rows, 'fixture')['sha']

def check_errors(label):
    rows = events('phase0-errors-' + label)
    packets = [r for r in rows if r['event'] == 'packet']
    assert sorted(r['code'] for r in packets) == list(range(-8, 0))
    passed = sum(r['errors'] == 1 and r['stopped'] == r['code'] and
                 r['presents'] == 0 and '_submit returned ' + str(r['code']) in r['message']
                 for r in packets)
    print(label, passed, 'of 8 stopped,', sum(r['presents'] for r in packets), 'extra Presents')
    assert passed == receipt(rows, 'finished' if label == 'after' else 'error')['passed']
    if label == 'after':
        assert passed == 8

if not __debug__:
    raise RuntimeError('Run with assertions enabled')
for name in ('before', 'after'):
    check_errors(name)
assert check_drive('before') == check_drive('after')
