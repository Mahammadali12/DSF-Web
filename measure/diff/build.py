from pathlib import Path
import shlex,subprocess as sp
d=Path('.bench/d')
root=d/'native-port'
source=Path('measure/diff')
arch=Path('.bench/4b/sites/native')
sp.run(['driver-wasm-port/.venv/bin/python',source/'plan.py'],check=True)
tar=sp.check_output(['git','archive','HEAD','native-port'])
sp.run(['tar','xf','-','-C',d],input=tar,check=True)
sp.run(['python3','gen_imports.py'],cwd=root,check=True)
sp.run(['cp','.bench/src/native-port/renderer',root],check=True)
f=root/'peloader.c'
s=f.read_text()
for old,new in [('void _start(void){','int __wrap_main(void){'),
                ('    setup_tls();','    setup_tls();\n    install_diff();'),
                ('frame_number++;flip();','frame_number++;if(frame_number==2910)report_diff();flip();'),
                ('static int load_and_run(', 'static int load_and_run(')]:
    assert s.count(old)==1
    s=s.replace(old,new)
s=s.replace('#include "draw.inc"','#include "draw.inc"\n#include "loader.inc"')
f.write_text(s)
cc=shlex.split((arch/'runtime.log').read_text().splitlines()[0])
link=shlex.split((arch/'link.log').read_text().splitlines()[0])[:-2]
for name in ('runtime','unwind'):
    link[link.index(str(arch/(name+'.o')))]=f'.bench/eh/native-{name}.o'
sp.run(cc[:cc.index('-c')]+['-I'+str(d),'-c',source/'diff.c','-o',d/'diff.o'],check=True)
for src in [f,d/'hooks.S']:
    sp.run(['gcc','-I'+str(source),'-m32','-ffreestanding','-fno-stack-protector','-fno-pic','-fno-builtin','-O2','-c',src,'-o',d/(src.stem+'.o')],check=True)
sp.run(link+['-Wl,--wrap=main','-Wl,-Ttext-segment=0x40000000',d/'peloader.o',d/'diff.o',d/'hooks.o',
             '.bench/eh/native-bind.o','-o',root/'peloader'],check=True)
print('linked bytes',(root/'peloader').stat().st_size)
