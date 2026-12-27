"""Stripped, fixed i386 PE discovery for fully decodable, pure code sections.
No symbol inputs. Infer entry candidates, then validate internal control flow.
Never use inferred bounds to discard instructions from the page router.
"""
from collections import defaultdict
from iced_x86 import Decoder,FlowControl as F,Mnemonic as M,OpKind as K,Register as R
import pefile

def discover(pe):
    h=pe.OPTIONAL_HEADER
    assert pe.FILE_HEADER.Machine==0x14c and h.Magic==267
    assert not pe.FILE_HEADER.NumberOfSymbols and not pe.FILE_HEADER.PointerToSymbolTable
    assert not any(h.DATA_DIRECTORY[i].Size for i in (0,5,6,9,13))
    sec,=[s for s in pe.sections if s.Characteristics&0x20000000]
    base=h.ImageBase+sec.VirtualAddress
    data=sec.get_data()[:sec.Misc_VirtualSize]
    assert not base%256 and len(data)==sec.Misc_VirtualSize
    marks=bytearray(len(data))
    code={}
    for i in Decoder(32,data,ip=base):
        assert not i.is_invalid,hex(i.ip)
        code[i.ip]=i
        marks[i.ip-base]=i.len
    evidence=defaultdict(set)
    evidence[h.ImageBase+h.AddressOfEntryPoint].add('entry')
    # A tail JMP through a known, fixed IAT cell cannot fall through.
    # Reject register jumps, table indexing and other memory operands.
    imports={sym.address for dll in getattr(pe,'DIRECTORY_ENTRY_IMPORT',())
             for sym in dll.imports}
    edges={i.near_branch_target for i in code.values()
           if i.flow_control in (F.CONDITIONAL_BRANCH,F.UNCONDITIONAL_BRANCH)}
    boundary='aligned-after-terminator'
    padding={M.INT3,M.NOP}
    for p,i in code.items():
        # An incoming intra-image branch can start a continuation, even
        # through an alignment NOP. Do not split this off as a new function.
        if p in edges:boundary=None
        if boundary and i.mnemonic in padding:continue
        if boundary and p%16==0:evidence[p].add(boundary)
        boundary=None
        if i.flow_control==F.RETURN or i.mnemonic==M.INT3:
            boundary='aligned-after-terminator'
        elif (i.flow_control==F.INDIRECT_BRANCH and i.mnemonic==M.JMP
              and i.op0_kind==K.MEMORY and i.memory_base==R.NONE
              and i.memory_index==R.NONE and not i.has_segment_prefix
              and i.memory_displacement in imports):
            boundary='aligned-after-import-tail'
        if i.flow_control==F.CALL:evidence[i.near_branch_target].add('direct')
        if i.mnemonic in (M.PUSH,M.MOV) and i.op_count and i.op_kind(i.op_count-1)==K.IMMEDIATE32:
            if i.immediate32 in code:evidence[i.immediate32].add('code-pointer')
        if i.flow_control in (F.CONDITIONAL_BRANCH,F.UNCONDITIONAL_BRANCH):
            assert i.near_branch_target in code
    roots=sorted(evidence)
    assert all(p in code and code[p].mnemonic not in padding for p in roots)
    spans={}
    for start,end in zip(roots,roots[1:]+[base+len(data)]):
        p=last=start
        while p<end:
            i=code[p]
            p=i.next_ip
            if i.mnemonic not in padding:last=p
        assert p==end and last>start
        spans[start]=[(start,last)]
    return (base,data,marks,spans),evidence

def read(path):
    return discover(pefile.PE(str(path)))[0]

if __name__=='__main__':
    import sys,hashlib,json
    from pathlib import Path
    image=Path(sys.argv[1]).read_bytes()
    (base,data,marks,spans),why=discover(pefile.PE(data=image))
    print(json.dumps(dict(sha256=hashlib.sha256(image).hexdigest(),bytes=len(data),
        instructions=sum(bool(n) for n in marks),
        functions={hex(p):sorted(why[p]) for p in spans}),indent=2))
