"""Profile the process and all its tasks across two frame barriers."""
from pathlib import Path
import ctypes,time,os,subprocess,signal,shutil,json

def snapshot(pid):
    base=Path('/proc')/str(pid)
    def task(t):
        cpu,ready,switches=map(int,(t/'schedstat').read_text().split())
        return [cpu,ready,switches]
    cid=ctypes.c_int()
    assert ctypes.CDLL(None).clock_getcpuclockid(pid,ctypes.byref(cid))==0
    clock=cid.value
    return [time.monotonic_ns(),time.clock_gettime_ns(clock),{t.name:task(t) for t in (base/'task').iterdir()},
            time.clock_gettime_ns(clock),time.monotonic_ns()]

def profile(game,renderer,begin,end):
    def sync(f):
        while not Path(f'pause-{f}').exists():
            if game.poll() is not None:raise RuntimeError('game exited')
            time.sleep(.0005)
    perf=shutil.which('perf') or str(Path('../usr/bin/perf').resolve())
    sync(begin)
    Path('maps').write_bytes(Path(f'/proc/{game.pid}/maps').read_bytes())
    cmd=[perf,'record','-p',str(game.pid),'-e','cpu-clock:u','-F','3001','-k','mono','-o','perf.data']
    print(cmd,flush=True)
    proc=subprocess.Popen(cmd)
    time.sleep(.15)
    pre=snapshot(game.pid)
    Path(f'go-{begin}').touch()
    sync(end)
    post=snapshot(game.pid)
    Path(f'go-{end}').touch()
    Path('cpu.json').write_text(json.dumps(dict(pid=game.pid,pre=pre,post=post,begin=begin,end=end),indent=2))
    proc.send_signal(signal.SIGINT)
    print('perf exit',proc.wait())
    with open('samples','w') as f:
        subprocess.run([perf,'script','--ns','-i','perf.data','-F','tid,time,ip,sym,dso'],stdout=f,check=True)
