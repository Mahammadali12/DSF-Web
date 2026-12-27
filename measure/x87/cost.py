"""Incremental, observable flag costs in the eager implementation."""
from pathlib import Path
import subprocess as sp, statistics,sys
from toolchain import common,native,link,wasm,ws,sdk,d
out=d/'cost'
out.mkdir(exist_ok=True)
def pinned(name):return sp.check_output(['git','show','1277184:measure/full/'+name],text=True)
def build():
    original=pinned('x87.h')
    (out/'x87.h').write_text(original)
    (out/'runtime.h').write_text(pinned('runtime.h'))
    files=[Path('measure/x87/cost.c')]
    for k in range(4):
        source=original
        if k<3:source=source.replace('FX_PE|(direction>0?FSW_C1:0)','FX_PE')
        if k<2:source=source.replace('if(direction)c->fsw|=FX_PE;','(void)direction;')
        if k==0:
            for flags in ('FX_IE','FX_ZE','(n.flags|d.flags)&FX_IE','n.flags|d.flags'):
                source=source.replace('c->fsw|='+flags+';','')
        header=out/f'cost{k}.h'
        header.write_text(source)
        f=out/f'unit{k}.c'
        files.append(f)
        f.write_text(pinned('runtime.h').replace('"x87.h"',f'"{header.name}"')+f'''
void root{k}(CPU*c,FXBits other){{FX_ROOT();}}
void div{k}(CPU*c,FXBits other){{FX_DIV(0,fx_unpack(other,64),0);}}
void rev{k}(CPU*c,FXBits other){{FX_DIV(0,fx_unpack(other,64),1);}}
''')
    for target,cc in [('native',native),('wasm',wasm)]:
        objects=[]
        for f in files:
            obj=out/(target+f.stem+'.o')
            sp.run([*cc,'-I'+str(out),*common,'-Wno-pragma-once-outside-header','-c',f,'-o',obj],check=True)
            objects.append(obj)
        if target=='native':args=[*link,*objects,'-lm']
        else:args=[sdk/'bin/wasm-ld','--no-entry','--export=measure','--threads=2',*objects,
                   '-L'+str(ws/'lib/wasm32-emscripten'),'-lc-mt','-lclang_rt.builtins-mt']
        sp.run([*args,'-o',out/target],check=True)
def report():
    node="""const {measure}=new WebAssembly.Instance(new WebAssembly.Module(require('fs').readFileSync(process.argv[1]))).exports;
for(let r=-1;r<7;r++)for(let j=0;j<12;j++){
 let id=(j+5*(r+1))%12,t=process.hrtime.bigint();
 let sum=measure(id,r<0?20000:524288)>>>0, elapsed=process.hrtime.bigint()-t;
 if(r>=0)console.log(id,sum,Number(elapsed));
}"""
    sums={}
    for target,cmd in [('native',[out/'native']),('wasm',['node','-e',node,out/'wasm'])]:
        data=sp.check_output(['taskset','-c','3',*cmd],text=True)
        times=[[] for _ in range(12)]
        for row in data.splitlines():
            i,s,t=map(int,row.split())
            assert sums.setdefault(i,s)==s
            times[i].append(t)
        for i,values in enumerate(times):
            mode=i%4
            if not mode:prev=0
            assert len(values)==7
            flags=sums[i]&4095
            assert flags==[0,1 if i<4 else 7,33 if i<4 else 39,545 if i<4 else 551][mode],(i,hex(flags))
            cost=statistics.median(values)/524288
            print(target,['sqrt','div','rev'][i//4],['result','IE/ZE/DE','PE','C1'][mode],
                  f'{sums[i]:08x}',*values,'ns/op %.4f delta %+.4f'%(cost,cost-prev))
            prev=cost
if __name__=='__main__':
    if 'build' in sys.argv:build()
    else:report()
