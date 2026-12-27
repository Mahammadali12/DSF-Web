"""Use the same private controls and timing as Stage 0. Never retry a failed batch."""
from pathlib import Path
import csv,struct,sys,os,subprocess as sp
d=Path('.bench/d')
profile=Path('measure/path/profile.py').read_text().replace("'-k','mono'","'-P','-k','mono'").replace('tid,time,ip,sym,dso','tid,time,ip,period,sym,dso')
(d/'profile.py').write_text(profile)
source=Path('measure/run.py').read_text().replace('measure/path/profile.py','.bench/d/profile.py')
name=sys.argv[1]
dest=Path('.bench')/name
if len(sys.argv)>2:
    batch=int(sys.argv[2])
    rows=list(csv.DictReader((d/'plan.tsv').open(),delimiter='\t'))
    ids=[int(r['id']) for r in rows if int(r['batch'])==batch]
    assert ids==list(range(min(ids),max(ids)+1))
    source=source.replace('.bench/src/native-port','.bench/d/native-port')
    source=source.replace('bin_dir.mkdir()',f"bin_dir.mkdir()\n(dest/'batch').write_bytes({struct.pack('<2I',min(ids),max(ids))!r})")
(d/'run.py').write_text(source)
sp.run(['python3',d/'run.py',name],env={**os.environ,'PROFILE':'1','ALL_THREADS':'1'},check=True)
log=(dest/'run.log').read_text().splitlines()
print(*[x for x in log if x.startswith(('[diff]','[CRASH]','[perf] end=27','perf exit'))],*log[-3:],sep='\n')
sp.run(['python3','measure/diff/report.py',name],check=True)
if (dest/'error.bin').exists() or log[-1]!='0' or not (dest/'cpu.json').exists() or (len(sys.argv)>2 and not (dest/'diff.bin').exists()):
    sys.exit(1)
