"""Use the unmodified B translation units and their exact compile commands."""
import subprocess as sp,shlex
from pathlib import Path
work=Path('.bench/eh')
for arch in ('native','wasm'):
    path=Path('.bench/4b/sites')/arch
    cc=shlex.split((path/'runtime.log').read_text().splitlines()[0])
    link=shlex.split((path/'link.log').read_text().splitlines()[0])[:-2]
    for src in ['full/runtime','full/unwind','eh/bind','eh/test']:
        obj=work/(arch+'-'+Path(src).name+'.o')
        sp.run(cc[:cc.index('-c')]+['-I'+str(work),'-c','measure/'+src+'.c','-o',str(obj)],check=True)
        old=str(path/(Path(src).name+'.o'))
        if old in link:link[link.index(old)]=str(obj)
        else:link.insert(link.index(str(path/'table.o')),str(obj))
    extra=['-Wl,--wrap=main'] if arch=='native' else ['--export=verify','--export=image_base']
    sp.run(link+extra+['-o',str(work/arch)],check=True)
    print(arch,'linked', (work/arch).stat().st_size,flush=True)
