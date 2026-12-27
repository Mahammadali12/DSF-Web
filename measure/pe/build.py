"""Use the same compiler options as the standalone x87 matrix."""
from pathlib import Path
import subprocess as sp,sys
sys.path.insert(0,'measure/x87')
from toolchain import common,native,link,wasm,ws,sdk

d=Path('.bench/pe')
src=Path('measure/pe')
def call(args):sp.run(args,check=True)
def module(objects,out,entry):
    call([sdk/'bin/wasm-ld','--no-entry','--import-memory','--shared-memory',
          '--initial-memory=33554432','--max-memory=33554432','--global-base=20971520',
          '--export=__stack_pointer','--export='+entry,'--threads=2',*objects,
          '-L'+str(ws/'lib/wasm32-emscripten'),'-lc-mt','-lclang_rt.builtins-mt','-o',out])
def translated():
    for arch,cc in [('native',native),('wasm',wasm)]:
        files=[src/'dispatch.c',*sorted((d/'lift').glob('*.c'))]
        if arch=='native':files.append(src/'host.c')
        objects=[]
        for unit in files:
            obj=d/(arch+unit.stem+'.o')
            trace=['-include',str(src/'trace.h')] if unit.name.startswith('code') else []
            call([*cc,*common,'-I'+str(d),*trace,'-DTRANSLATED','-c',unit,'-o',obj])
            objects.append(obj)
        if arch=='native':call([*link,*objects,'-pthread','-lm','-o',d/'native'])
        else:
            module(objects,d/'lift.wasm','run')
            profiled=[]
            for unit,obj in zip(files,objects,strict=True):
                if unit.name.startswith('code'):
                    obj=d/('profile'+unit.stem+'.o')
                    call([*cc,*common,'-I'+str(d),'-include',str(src/'trace.h'),'-DPROFILE',
                          '-DTRANSLATED','-c',unit,'-o',obj])
                profiled.append(obj)
            module(profiled,d/'profile.wasm','run')
def source():
    for name,mode in [('single',['-DSOURCE_SINGLE']),('double',[])]:
        obj=d/(name+'.o')
        call([*wasm,*common,*mode,'-ffreestanding','-fno-builtin','-c',src/'scene.c','-o',obj])
        module([obj],d/(name+'.wasm'),'scene')
        asm=sp.check_output([sdk/'bin/llvm-objdump','-d',d/(name+'.wasm')],text=True)
        (d/(name+'.asm')).write_text(asm)
        fp='f32' if name=='single' else 'f64'
        for op in ['add','sub','mul','div','sqrt']:assert fp+'.'+op in asm or fp+('x4' if fp=='f32' else 'x2')+'.'+op in asm
        print(name,'Wasm',fp,'arithmetic and sqrt confirmed')
if __name__=='__main__':
    if '--source' in sys.argv:source()
    else:translated()
