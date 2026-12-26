"""Run from a copied play.py, while the renderer waits for the input reply."""
from pathlib import Path
import subprocess, signal, time, json, collections, shutil

def snapshot(procs):
    stats={}
    for role,pid in procs.items():
        for task in sorted(Path('/proc',str(pid),'task').iterdir()):
            label=f'{role} {task.name} {task.joinpath("comm").read_text().strip()}'
            stats[label]=int((task/'schedstat').read_text().split()[0])
    return stats

def profile(game, renderer, begin, end):
    procs={'game':game.pid, 'renderer':renderer.pid}
    print(procs, flush=True)
    perf=shutil.which('perf') or str(Path('../usr/bin/perf').resolve())
    command=[perf,'record','-t',str(game.pid),'-e','cpu-clock:u','-F','997','-o','perf.data']
    def sync(f):
        while not Path(f'pause-{f}').exists():
            if game.poll() is not None:raise RuntimeError('game exited')
            time.sleep(.001)
    def resume(f):
        Path(f'go-{f}').touch()
    sync(begin)
    Path('maps').write_bytes(Path(f'/proc/{game.pid}/maps').read_bytes())
    print(command,flush=True)
    rec=subprocess.Popen(command)
    time.sleep(.15)
    before=snapshot(procs)
    resume(begin)
    sync(end)
    after=snapshot(procs)
    resume(end)
    if rec.poll() is None:rec.send_signal(signal.SIGINT)
    print('perf exit',rec.wait())
    Path('schedstat.json').write_text(json.dumps([before,after],indent=2))
    for label in sorted(before.keys() | after.keys()):
        if label not in before or label not in after:
            print(label, 'incomplete')
            continue
        ns=after[label]-before[label]
        print(f'{label} {ns} ns {ns/(end-begin)/1e6:.6f} ms/frame')
    if rec.returncode in (0,-signal.SIGINT) and Path("perf.data").exists():
        with open('samples','w') as f:
            subprocess.run([perf,'script','-i','perf.data','-F','ip,sym,dso'],stdout=f,check=True)
        counts=collections.Counter(Path('samples').read_text().splitlines())
        Path('addresses').write_text(''.join(f'{n} {l}\n' for l,n in counts.most_common()))
        print('samples',counts.total(), 'top addresses',counts.most_common(10))
