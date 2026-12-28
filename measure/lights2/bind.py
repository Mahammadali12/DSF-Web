"""Build host adapters only for named PE imports. Guest pointers are offsets
in the native buffer, linear addresses in Wasm. GL buffer offsets stay raw."""
from window import proto
from pathlib import Path
import pefile
pe=pefile.PE('blind/lights.exe')
opt=pe.OPTIONAL_HEADER
assert not any(opt.DATA_DIRECTORY[i].Size for i in (0,5,6,9,13))
host={
    'ExitProcess':'finish(MR32(sp+4));return UNWIND;',
    'BenchConfig':'c->eax=BenchConfig(MR32(sp+4));',
    'BenchLoop':'callback=MR32(sp+4);PRE_LOOP();BenchLoop(frame);',
    'BenchInspect':'BenchInspect(MR32(sp+4),ptr(MR32(sp+8)),MR32(sp+12),MR32(sp+16),MR32(sp+20),MR32(sp+24));',
    'BenchFinish':'report();c->eax=BenchFinish(MR32(sp+4));',
    'PlatformOpen':'PlatformOpen(MR32(sp+4),MR32(sp+8),ptr(MR32(sp+12)));',
    'PlatformClose':'PlatformClose();',
    'PlatformSwap':'PlatformSwap();'}
def gl(name):
    ret,params=proto(name)
    pre=''
    args=[]
    for i,param in enumerate(params,1):
        val=f'MR32(sp+{4*i})'
        if param.count('*')>1:
            assert name=='glShaderSource' and i==3
            pre='if(MR32(sp+8)!=1)fault(src,dest,UNSUPPORTED);const char *shader=ptr(MR32(MR32(sp+12)));'
            val='&shader'
        elif '*' in param:
            if name in ('glVertexAttribPointer','glDrawElements'):val='(void*)'+val
            else:val='nullable('+val+')'
        elif param.startswith('GLfloat '):val=f'MRF32(sp+{4*i})'
        args.append(val)
    assert ret in ('void','GLenum','GLuint','GLint'),ret
    return 'BEGIN_GL;'+pre+('' if ret=='void' else 'c->eax=')+name+'('+','.join(args)+');END_GL;'
cases=[]
init=[]
for lib in pe.DIRECTORY_ENTRY_IMPORT:
    for sym in lib.imports:
        name=sym.name.decode()
        assert lib.dll.lower()==(b'kernel32.dll' if name=='ExitProcess' else b'window.dll')
        body=gl(name) if name.startswith('gl') else host.pop(name)
        addr=sym.address
        init.append(f'MR32({addr}u)={addr}u;')
        cases.append(f'case {addr}u:{{/* {name} */ {body} break;}}')
assert not host
for sec in pe.sections:
    if sec.Characteristics&0x20000000:continue
    addr=opt.ImageBase+sec.VirtualAddress
    data=sec.get_data()[:sec.Misc_VirtualSize]
    if data:
        init.insert(0,'{static const unsigned char data[]={'+','.join(map(str,data))+'};'+
            f'__builtin_memcpy(ptr({addr}u),data,sizeof data);}}')
Path('iat.inc').write_text('\n'.join(cases)+'\n')
Path('image.inc').write_text(f'#define START {opt.ImageBase+opt.AddressOfEntryPoint}u\n#define LIMIT {opt.ImageBase+opt.SizeOfImage}u\nstatic void load(void){{\n'+'\n'.join(init)+'\n}\n')
print(len(cases),'IAT bindings, no code mapped')
