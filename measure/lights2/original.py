"""Reuse the local Wine toolchain and process checks, with isolated outputs."""
import os,sys,hashlib,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'lights'))
import trial
old=trial.d
d=trial.d=old.with_name(os.getenv('BUILD','lights2'))
for name in ('local','prefix'):
    if not (d/name).exists():(d/name).symlink_to(old/name)
trial.prefix=str(d/'prefix')
shutil.copyfile(Path(__file__).resolve().parents[1]/'lights/wine.sh',d/'wine.sh')
import compare
if __name__=='__main__':
    assert (d/'original.exe').read_bytes()==(d/'blind/lights.exe').read_bytes()
    for boxes,lights in [(768,17),(1024,18),(1536,19),(2048,20),(3072,22),(4096,24)]:
        if trial.trial(f'calibrate-{boxes}',boxes,lights,120,exe='original.exe')>=3:break
    else:raise RuntimeError('CPU calibration missed')
    print('selected',boxes,lights)
    (d/'scene').write_text(f'{boxes} {lights}\n')
    trial.trial('original-check',boxes,lights,24,1,exe='original.exe')
    ref=d/'original.bin'
    (d/'capture.bin').replace(ref)
    print('original',hashlib.sha256(ref.read_bytes()).hexdigest(),ref.stat().st_size,'bytes')
    frames=list(compare.records(ref,lights=lights,boxes=boxes))
    print('frames',len(frames),'vertices',sum(len(q)//8 for a,x in frames for q in a))
    if (boxes,lights)==(768,17):print('vs Build 1 original geometry',all(a==b for (a,x),(b,y) in zip(frames,compare.records(old/'original.bin'),strict=True)))
