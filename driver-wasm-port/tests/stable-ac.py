"""Supervise a full-build drive or series on continuous mains power (Linux)."""
import json
from pathlib import Path
import subprocess
import sys
import time

POWER = Path('/sys/class/power_supply')
CPU = Path('/sys/devices/system/cpu/cpu0/cpufreq')


def sample():
    mains = [p for p in POWER.glob('*') if (p/'type').read_text().strip() == 'Mains']
    return dict(online=any((p/'online').read_text().strip() == '1' for p in mains),
                governor=(CPU/'scaling_governor').read_text().strip(),
                preference=(CPU/'energy_performance_preference').read_text().strip(),
                maximum=(CPU/'scaling_max_freq').read_text().strip())


def main():
    if len(sys.argv) < 3:
        raise SystemExit('stable-ac.py POWER.jsonl COMMAND ...')
    start = sample()
    if not start['online'] or start['governor'] != 'performance' or start['preference'] != 'performance':
        raise SystemExit(f'Requires mains and performance policy, got {start}')
    with Path(sys.argv[1]).open('x') as log:
        def record():
            current = sample()
            print(json.dumps(dict(time=time.time(), **current)), file=log, flush=True)
            if current != start:
                raise RuntimeError(f'Unstable power {current}')
        record()
        with subprocess.Popen(sys.argv[2:]) as test:
            try:
                while test.poll() is None:
                    record()
                    try:
                        test.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        pass
                record()
                sys.exit(test.returncode)
            finally:
                if test.poll() is None:
                    test.terminate()


if __name__ == '__main__':
    main()
