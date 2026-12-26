"""Compile less frequently reached original PE paths into lazy side modules."""
from lift import *
import hashlib

def roots(known):
    # Find the outgoing edges cut off by the main module's build budget.
    direct=set()
    for a in sorted(known):
        for i in decode(a,4096):
            if i.ip>=a+2048:
                direct.add(i.ip)
                break
            if i.flow_control==F.NEXT:continue
            if i.flow_control in (F.CALL,F.UNCONDITIONAL_BRANCH,F.CONDITIONAL_BRANCH):
                if i.ip!=0x8579a3:direct.add(i.near_branch_target)
            if i.flow_control in (F.CALL,F.INDIRECT_CALL,F.CONDITIONAL_BRANCH):
                direct.add(i.next_ip)
            if (i.mnemonic==Mnemonic.JMP and i.op0_kind==K.MEMORY and
                not i.memory_base and i.memory_index and i.memory_index_scale==4 and
                lo<=i.memory_displacement<hi):
                TABLES.add((i.ip,i.memory_displacement))
            break
    direct.update(switch_roots())
    # Script bindings can push the callback directly (e.g. 0xaba4ed)
    # rather than using the paired name/function tables. Also recognize
    # MOV r32,imm32. Require the PE's aligned, INT3-padded function layout.
    for match in re.finditer(rb'[\x68\xb8-\xbf]',read(lo,hi-lo)):
        va=word(lo+match.start()+1)
        if lo<=va<hi and va%16==0 and read(va-1,1)==b'\xcc':
            direct.add(va)
    # Also cover aligned function pointers in read-only tables. Skip
    # isolated values unless they have recognizable function padding.
    pointers=set()
    ro=next(s for s in pe.sections if s.Name.rstrip(b'\0')==b'.rdata')
    start=base+ro.VirtualAddress
    for p in range(start+4,start+ro.Misc_VirtualSize-7,4):
        a=word(p)
        if a in known or a%16 or not lo<=a<hi:continue
        if lo<=word(p-4)<hi or lo<=word(p+4)<hi or read(a-1,1)==b'\xcc':
            pointers.add(a)
    return sorted(a for a in (direct|pointers)-known if lo<=a<hi)

def build():
    layout=json.loads((OUT/'layout.json').read_text())
    known={v for v, in struct.iter_unpack('<I',(OUT/'dispatch.bin').read_bytes())}
    q=deque(roots(known))
    print('Starting with',len(q),'cold roots',flush=True)
    data=bytearray()
    modules=[]
    failures={}
    probe=None
    while q:
        compiled={}
        while q and len(compiled)<12000:
            v=q.popleft()
            if v in known or not lo<=v<hi:continue
            text,edges,n,error=block(v)
            if error:failures[error[0]]=error[1:]
            if probe is None and read(v,1)==b'\xc3' and n==1:probe=v
            compiled[v]=(text,n)
            known.add(v)
            # Preserve immediate successors in the same module where
            # possible. Breadth-first traversal split short routines across
            # many modules, adding synchronous loads on a single guest call.
            q.extendleft(reversed(edges))
        q.extend(sorted(switch_roots()-known))
        TABLES.clear()
        if not compiled:break
        offset=len(known)-len(compiled)+1
        blob=emit(compiled,failures,offset)
        number=len(modules)
        (OUT/f'cold-{number}.wasm').write_bytes(blob)
        modules.append(dict(offset=offset,count=len(compiled),sha256=hashlib.sha256(blob).hexdigest()))
        data.extend(struct.pack(f'<{len(compiled)}I',*compiled))
        print(number,len(compiled),len(blob),flush=True)
        EDGES.clear()
        LOCAL.clear()
        CALLS.clear()
    (OUT/'cold.bin').write_bytes(data)
    layout['cold']=dict(sha256=hashlib.sha256(data).hexdigest(),modules=modules,probe=probe)
    (OUT/'layout.json').write_text(json.dumps(layout))
    (OUT/'cold-missing.json').write_text(json.dumps({hex(k):v for k,v in failures.items()},indent=1))
    print('Side modules:',len(modules),'blocks:',len(data)//4,'stops:',len(failures))

if __name__=='__main__':build()
