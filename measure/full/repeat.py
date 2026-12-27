"""Run the fixed three-trial acceptance check once against the linked r2 binaries."""
import csv
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess as sp
import time

root = Path('.bench/4b/r2')
bench = root/'bench'
out = root/'repeat'
cpu = Path('/sys/devices/system/cpu/cpu3')
freq = cpu/'cpufreq'
siblings = [int(x) for x in (cpu/'topology/thread_siblings_list').read_text().strip().split(',')]
other = next(n for n in siblings if n != 3)
original_log = (root/'relink.log').read_text().splitlines()

def check_files():
    for arch in ('native','wasm'):
        manifest = bench/(arch+'.sha256')
        expected = next(s for s in original_log if s.startswith(arch+' image objects reused '))
        assert hashlib.file_digest(manifest.open('rb'),'sha256').hexdigest()==expected.split()[-1]
        sp.run(['sha256sum','--check','--quiet',manifest],check=True)
        print('verified',expected)
    for name in ('original','native','bench.wasm','scores.json'):
        file = bench/name
        with file.open('rb') as f:
            digest = hashlib.file_digest(f,'sha256').hexdigest()
        prefix = str(file)+' bytes ' if name in ('native','bench.wasm') else name+' '
        assert digest==next(s for s in original_log if s.startswith(prefix)).split()[-1]
        print('verified',name,digest)

def sample(pid):
    # A single direct child is active in the benchmark thread at a time.
    # Only record its name, pid and CPU counters, never unrelated command lines.
    p = Path('/proc')/str(pid)/'task'/str(pid)/'children'
    child,phase = 0,'gap'
    try:
        children=p.read_text().split()
        if children:
            child=int(children[0])
            phase=(Path('/proc')/str(child)/'comm').read_text().strip()
    except (ProcessLookupError,FileNotFoundError):
        pass
    def ticks(line):
        v=[int(x) for x in line.split()[1:9]]
        return sum(v),sum(v)-v[3]-v[4]
    lines=Path('/proc/stat').read_text().splitlines()
    return [time.monotonic_ns(),child,phase,int((freq/'scaling_cur_freq').read_text()),
            *ticks(lines[0]),*ticks(lines[4]),*ticks(lines[other+1]),
            Path('/proc/loadavg').read_text().split()[0]]

def trial(i):
    d=out/str(i)/'bench'
    d.mkdir(parents=True)
    for name in ('original','native','bench.wasm','scores.json'):
        (d/name).symlink_to((bench/name).resolve())
    print('run',i,'UTC',time.strftime('%F %T',time.gmtime()),flush=True)
    rows=[]
    with (d/'trial.log').open('w') as f:
        proc=sp.Popen(['taskset','-c','3','python3','-u','measure/cpu/trial.py',str(d)],
                      stdout=f,stderr=sp.STDOUT)
        while proc.poll() is None:
            rows.append(sample(proc.pid))
            time.sleep(.05)
        assert proc.wait()==0,(d/'trial.log').read_text()[-800:]
    with (d/'samples.csv').open('w') as f:
        w=csv.writer(f)
        w.writerow('ns child phase kHz total busy cpu3 busy3 sibling busySibling load1'.split())
        w.writerows(rows)
    print(*((d/'trial.log').read_text().splitlines()[:3]),sep='\n')
    start,end=rows[0],rows[-1]
    for key,j in [('host',4),('CPU3',6),('sibling',8)]:
        print(key,'busy pct',round(100*(end[j+1]-start[j+1])/(end[j]-start[j]),2))
    print('load1 start/end',start[-1],end[-1])
    for phase in sorted(set(r[2] for r in rows)-{'gap'}):
        sub=[r for r in rows if r[2]==phase]
        khz=[r[3] for r in sub]
        print(phase,'first pid',sub[0][1],'samples',len(khz),'CPU3 kHz min median max',
              min(khz),statistics.median(khz),max(khz))
    text=sp.check_output(['python3','measure/full/ceiling.py',f'r2/repeat/{i}'],text=True)
    (d/'ceiling.log').write_text(text)
    print(text,flush=True)
    return text.strip().endswith(' PASS')

if __name__=='__main__':
    check_files()
    print('CPU3 siblings',siblings,'governor',(freq/'scaling_governor').read_text().strip())
    if 'verify' not in os.sys.argv:
        out.mkdir()
        # Three precommitted observations form item A. No retries or selection.
        outcomes=[trial(i) for i in (1,2,3)]
        check_files()
        print('repeat gate',outcomes,'PASS' if all(outcomes) else 'MARGINAL')
