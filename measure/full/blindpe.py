"""Stripped, preferred-base i386 PE discovery, including mixed code/data.
No symbol inputs. Infer entry candidates, then validate internal control flow.
Never use inferred bounds to discard instructions from the page router.
"""
from collections import defaultdict
from iced_x86 import Decoder,FlowControl as F,Mnemonic as M,OpKind as K,Register as R
import pefile
from pelayout import layout
from reachable import follow,data_targets

def direct_tails(code, evidence, imports, pe):
    """Conservative sibling calls for the fixed, caller-cleanup PE frontend."""
    from bisect import bisect_right
    from iced_x86 import InstructionInfoFactory, OpAccess
    info=InstructionInfoFactory()
    roots=sorted(evidence)
    incoming=defaultdict(list)
    prev={}
    for i in code.values():
        prev[i.next_ip]=i
        if i.flow_control in (F.UNCONDITIONAL_BRANCH,F.CONDITIONAL_BRANCH):
            incoming[i.near_branch_target].append(i)
    # A pointer in a data section might be a switch destination. Do not
    # promote it on the strength of a jump. No relocation/symbol input.
    data=[s.get_data() for s in pe.sections if not s.Characteristics&0x20000000]

    def restored(root,limit,src):
        pending=[(root,0)]
        seen={}
        while pending:
            p,depth=pending.pop()
            if p not in code or not root<=p<limit or depth<0:return False
            if p in seen:
                if seen[p]!=depth:return False
                continue
            seen[p]=depth
            i=code[p]
            if p==src:continue
            f=i.flow_control
            if f==F.RETURN:
                if depth or i.stack_pointer_increment!=4:return False
                continue
            if f in (F.CONDITIONAL_BRANCH,F.UNCONDITIONAL_BRANCH):
                pending.append((i.near_branch_target,depth))
                if f==F.UNCONDITIONAL_BRANCH:continue
            elif f in (F.CALL,F.INDIRECT_CALL):
                # Return address push/pop cancel in the cdecl ABI.
                if f==F.INDIRECT_CALL and not (i.op0_kind==K.MEMORY and
                    i.memory_base==i.memory_index==R.NONE and i.memory_displacement in imports):
                    return False
            elif f!=F.NEXT:return False
            elif i.mnemonic in (M.PUSH,M.POP):
                if i.op0_kind==K.REGISTER and i.op0_register in (R.SP,R.ESP):return False
                depth-=i.stack_pointer_increment
            elif (i.mnemonic in (M.ADD,M.SUB) and i.op0_register==R.ESP
                  and i.op1_kind in (K.IMMEDIATE8TO32,K.IMMEDIATE32)):
                n=i.immediate(1)
                if n>0x7fffffff:return False
                depth+=n if i.mnemonic==M.SUB else -n
            elif any(r.register in (R.SP,R.ESP) and r.access not in
                     (OpAccess.READ,OpAccess.COND_READ) for r in info.info(i).used_registers()):
                return False
            pending.append((i.next_ip,depth))
        return seen.get(src)==0

    for dst,edges in incoming.items():
        if dst in evidence or len(edges)!=1:continue  # shared tail
        j=edges[0]
        if j.mnemonic!=M.JMP or j.flow_control!=F.UNCONDITIONAL_BRANCH:continue
        a,b=bisect_right(roots,j.ip),bisect_right(roots,dst)
        if not a or not b or a==b:continue  # local continuation
        if code[dst].mnemonic in (M.INT3,M.NOP,M.UD2):continue
        if any(dst.to_bytes(4,'little') in buf for buf in data):continue
        # Require both a dead preceding path and alignment or padding.
        p=dst
        while p in prev and prev[p].mnemonic in (M.INT3,M.NOP) and prev[p].ip not in incoming:
            p=prev[p].ip
        if p not in prev or (p==dst and dst%16):continue
        term=prev[p]
        if term.flow_control not in (F.RETURN,F.UNCONDITIONAL_BRANCH) and term.mnemonic!=M.UD2:continue
        # Reject jumps into/out of the candidate from other local blocks.
        end=roots[b] if b<len(roots) else max(prev)
        if any((dst<=i.ip<end)!=(dst<=target<end)
               for target,users in incoming.items() for i in users if i.ip!=j.ip):continue
        if restored(roots[a-1],roots[a] if a<len(roots) else max(prev),j.ip):
            yield dst

def discover(pe):
    h=pe.OPTIONAL_HEADER
    assert pe.FILE_HEADER.Machine==0x14c and h.Magic==267
    plan=layout(pe)
    sec,=[s for s in pe.sections if s.Characteristics&0x20000000]
    base=h.ImageBase+sec.VirtualAddress
    data=sec.get_data()[:sec.Misc_VirtualSize]
    assert not base%256 and len(data)==sec.Misc_VirtualSize
    marks=bytearray(len(data))
    evidence=defaultdict(set)
    evidence[h.ImageBase+h.AddressOfEntryPoint].add('entry')
    if plan['tls']:
        for fn in plan['tls']['callbacks']:evidence[fn].add('tls-callback')
    mixed=bool(plan['highlow'] or plan['tls'])
    if mixed:
        pointers=data_targets(pe,base,len(data))
        code=follow(data,base,evidence,pointers)
    else:
        code={i.ip:i for i in Decoder(32,data,ip=base)}
    for p,i in code.items():
        assert not i.is_invalid,hex(i.ip)
        marks[p-base]=i.len
    # A tail JMP through a known, fixed IAT cell cannot fall through.
    # Reject register jumps, table indexing and other memory operands.
    imports={sym.address for dll in getattr(pe,'DIRECTORY_ENTRY_IMPORT',())
             for sym in dll.imports}
    edges={i.near_branch_target for i in code.values()
           if i.flow_control in (F.CONDITIONAL_BRANCH,F.UNCONDITIONAL_BRANCH)}
    boundary='aligned-after-terminator'
    padding={M.INT3,M.NOP}
    prev=None
    for p,i in code.items():
        if mixed and (prev is None or prev.next_ip!=p):
            boundary=None
            # An isolated aligned indirect target can be a callback. Exclude
            # ordinary direct branches and dense switch cases inside functions.
            if p in pointers and p not in edges and not p%16 and i.mnemonic not in padding:
                evidence[p].add('isolated-relocated-target')
        prev=i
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
            if i.immediate32 in code and code[i.immediate32].mnemonic not in padding:evidence[i.immediate32].add('code-pointer')
        if i.flow_control in (F.CONDITIONAL_BRANCH,F.UNCONDITIONAL_BRANCH):
            assert i.near_branch_target in code
    for p in list(direct_tails(code,evidence,imports,pe)):
        evidence[p].add("restored-direct-tail")
    roots=sorted(evidence)
    assert all(p in code and code[p].mnemonic not in padding for p in roots)
    spans={}
    for start,end in zip(roots,roots[1:]+[base+len(data)]):
        p=last=start
        while p<end and p in code:
            i=code[p]
            p=i.next_ip
            if i.mnemonic not in padding:last=p
        assert (p==end or mixed and p<end) and last>start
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
