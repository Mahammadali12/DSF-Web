from build import *
p=d/'prof'
p.mkdir(exist_ok=True)
node=Path(sp.check_output(['which','node'],text=True).strip())
call(['gcc','-O2','-fPIC','-shared','-I'+str(node.parents[1]/'include/node'),src/'samples.c','-lrt','-o',p/'sample.node'])
for arch,cc in [('native',native),('wasm',wasm)]:
    files=[src/'dispatch.c',*sorted((d/'lift').glob('*.c'))]
    if arch=='native':files.append(src/'host.c')
    objects=[]
    for unit in files:
        obj=p/(arch+unit.stem+'.o')
        trace=['-include',str(src/'trace.h'),'-DPROFILE'] if unit.name.startswith('code') else []
        call([*cc,*common,'-g','-I'+str(d),*trace,'-DTRANSLATED','-DSAMPLE','-c',unit,'-o',obj])
        objects.append(obj)
    if arch=='native':call([*link,*objects,'-pthread','-lm','-lrt','-o',p/'debug'])
    else:module(objects,p/'debug.wasm','run')
