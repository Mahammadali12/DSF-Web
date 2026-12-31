"""Use the same private controls and timing as Stage 0. Never retry a failed batch."""
from pathlib import Path
import csv,struct,sys,os,subprocess as sp
from paths import work as d
import hashlib
profile=Path('measure/path/profile.py').read_text().replace("'-k','mono'","'-P','-k','mono'").replace('tid,time,ip,sym,dso','tid,time,ip,period,sym,dso')
(d/'profile.py').write_text(profile)
source=Path('measure/run.py').read_text().replace('measure/path/profile.py',str(d/'profile.py'))
name=sys.argv[1]
dest=Path('.bench')/name
if len(sys.argv)>2:
    batch=int(sys.argv[2])
    rows=list(csv.DictReader((d/'plan.tsv').open(),delimiter='\t'))
    ids=[int(r['id']) for r in rows if int(r['batch'])==batch]
    assert ids==list(range(min(ids),max(ids)+1))
    if 'DSF_BUILD_DIR' not in source:raise RuntimeError('Launcher no longer selects a private build')
    os.environ['DSF_BUILD_DIR']=str(d.resolve())
    # Keep Wwise active and mute only the playback sink.
    if source.count("DSF_MUTE='1'")!=1:raise RuntimeError('Unknown playback setup')
    source=source.replace("DSF_MUTE='1'","DSF_MUTE='', DSF_SILENT_OUTPUT='1'")
    source=source.replace('bin_dir.mkdir()',f"bin_dir.mkdir()\n(dest/'batch').write_bytes({struct.pack('<2I',min(ids),max(ids))!r})")
(d/'run.py').write_text(source)
sp.run(['python3',d/'run.py',name],env={**os.environ,'PROFILE':'1','ALL_THREADS':'1'},check=True)
if len(sys.argv)>2:
    def digest(path):
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    loaded=digest(dest/'native-port/peloader')
    if loaded!=digest(d/'native-port/peloader'):raise RuntimeError('Differential loader mismatch')
    print('Verified loader',loaded,flush=True)
log=(dest/'run.log').read_text().splitlines()
print(*[x for x in log if x.startswith(('[diff]','[CRASH]','[perf] end=27','perf exit'))],*log[-3:],sep='\n')
sp.run(['python3','measure/diff/report.py',name],check=True)
if (dest/'error.bin').exists() or log[-1]!='0' or not (dest/'cpu.json').exists() or (len(sys.argv)>2 and not (dest/'diff.bin').exists()):
    sys.exit(1)
