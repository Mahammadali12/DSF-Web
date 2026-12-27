"""Generate IAT bindings from only the PE and the host API declarations."""
from pathlib import Path
import re,pefile,struct
d=Path('.bench/lights')
pe=pefile.PE(str(d/'blind/lights.exe'))
opt=pe.OPTIONAL_HEADER
base=opt.ImageBase
assert not any(opt.DATA_DIRECTORY[i].Size for i in (0,5,6,9,13))
text=(d/'raylib.h').read_text()+(d/'rlgl.h').read_text()
sizes=dict(int=4,float=4,Color=4,Vector2=8,Rectangle=16,Texture2D=20,Image=20,RenderTexture2D=44)
def binding(name):
    m=re.search(r'^RLAPI (\w+) '+name+r'\((.*?)\);',text,re.M)
    assert m,name
    ret,args=m.groups()
    pos=4
    sret=ret in ('Texture2D','Image','RenderTexture2D')
    if sret:pos+=4
    params=[]
    for decl in ([] if args=='void' else args.split(', ')):
        if '*' in decl:
            assert decl.startswith(('const char *','const Vector2 *'))
            params.append(f'ptr(MR32(sp+{pos}))')
            pos+=4
        else:
            typ=decl.rsplit(' ',1)[0]
            if typ=='unsigned int':typ='U'
            params.append(f'ARG({typ},{pos})')
            pos+=4 if typ=='U' else sizes[typ]
    call=name+'('+','.join(params)+')'
    if sret:return f'c->eax=MR32(sp+4);*({ret}*)ptr(c->eax)={call};'
    if ret=='Color':return f'Color color={call};__builtin_memcpy(&c->eax,&color,4);'
    if ret=='void':return call+';'
    assert ret in ('bool','int')
    return 'c->eax='+call+';'
host={
    ('kernel32.dll','ExitProcess'):'finish(MR32(sp+4));return UNWIND;',
    ('bench.dll','BenchConfig'):'c->eax=BenchConfig(MR32(sp+4));',
    ('bench.dll','BenchLoop'):'callback=MR32(sp+4);BenchLoop(frame);',
    ('bench.dll','BenchInspect'):'BenchInspect(MR32(sp+4),ptr(MR32(sp+8)),MR32(sp+12),MR32(sp+16),MR32(sp+20),MR32(sp+24));',
    ('bench.dll','BenchFinish'):'stats(guestCalls,relaxed,imports);c->eax=BenchFinish(MR32(sp+4));'}
cases=[]
init=[]
for lib in pe.DIRECTORY_ENTRY_IMPORT:
    dll=lib.dll.decode().lower()
    for sym in lib.imports:
        name=sym.name.decode()
        body=binding(name) if dll=='raylib.dll' else host.pop((dll,name))
        # IAT slots themselves are distinct, non-code dispatch tokens.
        addr=sym.address
        init.append(f'MR32({addr}u)={addr}u;')
        cases.append(f'case {addr}u:{{/* {dll}!{name} */ {body} break;}}')
assert not host
for sec in pe.sections:
    if sec.Characteristics&0x20000000:continue
    addr=base+sec.VirtualAddress
    buf=sec.get_data()[:sec.Misc_VirtualSize]
    if buf:
        init.insert(0,'{static const unsigned char data[]={'+','.join(map(str,buf))+'};'+
            f'__builtin_memcpy(ptr({addr}u),data,sizeof data);}}')
(d/'iat.inc').write_text('\n'.join(cases)+'\n')
(d/'image.inc').write_text(f'#define START {base+opt.AddressOfEntryPoint}u\n#define LIMIT {base+opt.SizeOfImage}u\nstatic void load(void){{\n'+'\n'.join(init)+'\n}\n')
print(len(cases),'IAT bindings including ExitProcess, no guest executable section mapped')
