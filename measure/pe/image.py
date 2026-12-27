"""Prepare the virtual layout of just the self-built, fixed PE and audit its code."""
from pathlib import Path
import collections,pefile,subprocess,struct,re
from iced_x86 import Decoder,FlowControl as F

d=Path('.bench/pe')
pe=pefile.PE(str(d/'scene.exe'))
h=pe.OPTIONAL_HEADER
assert h.Magic==267 and pe.FILE_HEADER.Machine==0x14c
assert not any(h.DATA_DIRECTORY[i].Size for i in (1,5,9,13))
assert not subprocess.check_output(['llvm-nm','-u',d/'scene.obj'])
base=h.ImageBase
text,=[s for s in pe.sections if s.Characteristics&0x20000000]
start=base+text.VirtualAddress
body=text.get_data()[:text.Misc_VirtualSize]
ins=list(Decoder(32,body,ip=start))
assert sum(i.len for i in ins)==len(body) and all(not i.is_invalid for i in ins)
assert not re.search(r'\b(?:[xyz]mm|mm)\d', (d/'scene.asm').read_text())
ops=collections.Counter(str(i).split()[0] for i in ins)
assert all(ops[k] for k in ['fsqrt','fldcw','fistp','fmul','faddp','fdivr'])
exports={base+s.address:s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols}
assert exports[base+h.AddressOfEntryPoint]=='scene'
assert all(i.near_branch_target in exports for i in ins if i.flow_control==F.CALL)
jump,=[i for i in ins if i.flow_control==F.INDIRECT_BRANCH]
call,=[i for i in ins if i.flow_control==F.INDIRECT_CALL]
assert jump.memory_index_scale==4
image=pe.get_memory_mapped_image()
cases=struct.unpack_from('<8I',image,jump.memory_displacement-base)
assert len(set(cases))==8 and set(cases)<={i.ip for i in ins}
print('PE32 imports 0 undefined 0 SIMD registers 0 functions',len(exports),'instructions',len(ins))
print('x87',sorted((k,n) for k,n in ops.items() if k.startswith('f')))
print('call %08x switch %08x'%(call.ip,jump.ip),*(f'{x:08x}' for x in cases))
(d/'image.bin').write_bytes(image.ljust(h.SizeOfImage,b'\0'))
with (d/'image.h').open('w') as f:
    for name,value in [('BASE',base),('SIZE',h.SizeOfImage),('ENTRY',base+h.AddressOfEntryPoint),
                       ('CODE',start),('LENGTH',len(body))]:
        print(f'#define PE_{name} {value}u',file=f)
    print('#define REQUIRED_PCS',','.join(str(v)+'u' for v in [*exports,*cases]),file=f)
    print('#define INDIRECT_SITE',call.ip,file=f)
    print('#define JUMP_SITE',jump.ip,file=f)
    print('#define SHADER_A',next(a for a,n in exports.items() if n=='opaque'),file=f)
    print('#define SHADER_B',next(a for a,n in exports.items() if n=='blend'),file=f)
# Omit executable bytes entirely in the module's memory initialization.
(d/'memory.bin').write_bytes(bytes(text.VirtualAddress+len(body))+image[text.VirtualAddress+len(body):])
(d/'base').write_text(str(base))
with (d/'image.h').open('a') as f:
    for a,name in exports.items():
        if name in ('integrate','raster'):print('#define PE_'+name.upper(),a,file=f)
