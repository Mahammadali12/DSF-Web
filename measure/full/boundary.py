"""Audit all generated fast exits and link an independent call/unwind probe."""
from pathlib import Path
import csv, json, re, shlex, sys, subprocess as sp
import pefile
from iced_x86 import Decoder, Register
d=Path('.bench/4b')/sys.argv[1]
b=d/'boundary'
b.mkdir(exist_ok=True)
entries={int(r['entry'],16):r['unit'] for r in csv.DictReader((d/'fused.tsv').open(),delimiter='\t')}
pe=pefile.PE('Driver.exe',fast_load=True)
sec,=[s for s in pe.sections if s.Characteristics&0x20000000]
base=sec.VirtualAddress+pe.OPTIONAL_HEADER.ImageBase
data=sec.get_data()
# Derive a fused PUSH imm8 / CALL rel32 / RET with a distinct target page.
for m in re.finditer(rb'\x6a(.)\xe8(.{4})\xc3',data,re.S):
    entry=base+m.start()
    resume=entry+7
    target=(resume+int.from_bytes(m[2],'little',signed=True))&0xffffffff
    if entry in entries and entry>>8!=target>>8 and base<=target<base+len(data):break
else:raise AssertionError('no caller')
facts=dict(CALL_SITE=entry,DESTINATION=target,RESUME=resume,ARGUMENT=int.from_bytes(m[1],'little',signed=True)&0xffffffff)
# Find a real four-word forward copy. Derive its member offset from
# the store instead of assuming a particular object layout or address.
for ip in sorted(entries):
    pos=ip-base
    if not data.startswith(bytes.fromhex("8b4424048b10"),pos):continue
    dec=Decoder(32,data[pos:pos+64],ip=ip)
    seq=[dec.decode() for _ in range(10)]
    offset=seq[2].memory_displacement
    if not 4<=offset<=2048:continue
    if str(seq[0])!='mov eax,[esp+4]' or str(seq[-1])!='ret 4':continue
    def pair(k):
        load,store=seq[1+k*2:3+k*2]
        reg=Register.EDX if k<3 else Register.EAX
        return (str(load).startswith('mov ') and str(store).startswith('mov ') and
                load.op0_register==store.op1_register==reg and
                load.memory_base==Register.EAX and store.memory_base==Register.ECX and
                load.memory_index==store.memory_index==Register.NONE and
                load.memory_displacement==4*k and store.memory_displacement==offset+4*k)
    if all(pair(k) for k in range(4)):break
else:raise AssertionError('no forward copy')
facts.update(COPY_SITE=ip,MEMBER=offset)
print('alias probe',*[str(i) for i in seq])
(b/'boundary.h').write_text(''.join(f'#define {k} {v}u\n' for k,v in facts.items()))
print('derived boundary probe',facts)
if sys.argv[2]=='audit':
    calls=returns=0
    regs=set('eax ebx ecx edx esp ebp esi edi cf pf af zf sf of'.split())
    sites=set()
    for f in d.glob('code*.c'):
        text=f.read_text()
        fast=text.split('#define RG_(x) _r_##x\n',1)[1].split('#undef RG_',1)[0]
        assert 'fault(' not in fast and '__builtin_trap' not in fast
        for address in re.findall(r'static inline int body(\d+)\(',fast):
            assert entries[int(address)]==f.name and int(address) not in sites
            sites.add(int(address))
            assert f'if(c->eip=={address}u)return body{address}(t);' in text
        for line in fast.splitlines():
            if 'invoke(' in line:
                assert line.endswith('return UNWIND;LR_FG;LR_FF;')
                calls+=1
            elif 'return RETURNED;' in line:
                returns+=1
            else:continue
            assert set(re.findall(r'c->(\w+)=_r_\1;',line.split('if(invoke(')[0]))==regs
    assert sites==set(entries)
    print('entry guards',len(entries),'synchronized calls',calls,'synchronized returns',returns)
    for name,r in json.loads(Path('.bench/stage2/scores.json').read_text()).items():
        print(name,r['ip'],'unit',entries.get(int(r['ip'],16),'router'))
    sys.exit()
for arch in ('native','wasm'):
    source=d/arch
    cmd=shlex.split((source/'runtime.log').read_text().splitlines()[0])
    obj=b/(arch+'.o')
    sp.run(cmd[:cmd.index('-c')]+['-I'+str(b),'-c','measure/full/boundary.c','-o',str(obj)],check=True)
    link=shlex.split((source/'link.log').read_text().splitlines()[0])
    binary=b/arch
    extra='-Wl,--wrap=main' if arch=='native' else '--export=boundary'
    sp.run(link[:-2]+[str(obj),extra,'-o',str(binary)],check=True)
