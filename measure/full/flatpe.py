"""PE32 input contract for controlled fixtures: exported functions, pure code,
one fixed executable section, separate data. No inference from prologues."""
from pathlib import Path
import pefile
from iced_x86 import Decoder,FlowControl as F,Mnemonic as M

def read(path):
    pe=pefile.PE(str(path))
    h=pe.OPTIONAL_HEADER
    if not h.DATA_DIRECTORY[0].Size:
        from blindpe import discover
        return discover(pe)[0]
    assert pe.FILE_HEADER.Machine==0x14c and h.Magic==267
    assert not any(h.DATA_DIRECTORY[i].Size for i in (1,5,9,13))
    section,=[s for s in pe.sections if s.Characteristics&0x20000000]
    base=h.ImageBase+section.VirtualAddress
    data=section.get_data()[:section.Misc_VirtualSize]
    assert not base%256 and len(data)==section.Misc_VirtualSize
    marks=bytearray(len(data))
    decoded={}
    for i in Decoder(32,data,ip=base):
        assert not i.is_invalid,hex(i.ip)
        marks[i.ip-base]=i.len
        decoded[i.ip]=i
    roots=sorted({h.ImageBase+s.address for s in pe.DIRECTORY_ENTRY_EXPORT.symbols})
    assert roots[0]==base and h.ImageBase+h.AddressOfEntryPoint in roots
    assert all(p in decoded for p in roots)
    for i in decoded.values():
        if i.flow_control==F.CALL:assert i.near_branch_target in roots
        if i.flow_control in (F.CONDITIONAL_BRANCH,F.UNCONDITIONAL_BRANCH):
            assert i.near_branch_target in decoded
    # Only trim trailing NOPs for optional fusion. The router covers them too.
    spans={}
    for start,end in zip(roots,roots[1:]+[base+len(data)]):
        p=last=start
        while p<end:
            i=decoded[p]
            p=i.next_ip
            if i.mnemonic!=M.NOP:last=p
        assert last>start and p==end
        spans[start]=[(start,last)]
    print('PE code',len(data),'bytes',len(decoded),'instructions',len(spans),'exports')
    return base,data,marks,spans
