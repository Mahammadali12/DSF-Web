from read import *
import pefile,capstone
pe=pefile.PE('Driver.exe',fast_load=True)
mem=pe.get_memory_mapped_image()
md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
pcs=collections.Counter()
for c in samples.values():pcs.update(c)
def dump(pc):
    pos=pc-base
    # An IP sample is an instruction boundary. Require a valid decode from
    # preceding compiler padding or start at the sampled IP itself.
    i=mem.rfind(b'\xcc\xcc',max(0,pos-1024),pos)
    origin=i+2
    while origin<pos and mem[origin]==204:origin+=1
    def lines(at):return list(md.disasm(mem[at:pos+66],base+at))
    seq=lines(origin)
    if i==-1 or not any(a.address==pc for a in seq):seq=lines(pos)
    print(f'\nIP {pc:08x} hits={pcs[pc]}')
    for a in seq:
        if pc-48<=a.address<pc+54:
            print('>' if a.address==pc else ' ',f'{a.address:08x}',a.mnemonic,a.op_str)
seen=set()
for t,c in sorted(samples.items()):
    for a,n in c.most_common(3):
        if a not in seen:dump(a);seen.add(a)
for a in sorted({e.pc for e in events if e.pc and e.op in (10,12,18)}):
    if a not in seen:dump(a)
