"""Recompile sampled long leaf blocks. Keep original hot and cold dispatch indices."""
from pathlib import Path
import json, re, sys, struct
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import lift as L
from iced_x86 import Register as R, RegisterExt, OpKind as K, InstructionInfoFactory, OpAccess
from wasmtime import wat2wasm
from access import access_checks

factory=InstructionInfoFactory()
out=Path('build/x86')
base=Path('build/driver.wasm')
def select_words():
    code=Path('x86/select.wat').read_text()
    guards=[]
    for ptr in ('dstPtr','aPtr','bPtr','maskPtr'):
        mode=2 if ptr=='dstPtr' else 1
        a=f'(local.get ${ptr})'
        guards.append(f"""
          (br_if $slow (i32.ge_u {a} (i32.const {L.LIMIT})))
          (br_if $slow (i32.gt_u (i32.and {a} (i32.const 4095)) (i32.const 4080)))
          (br_if $slow (i32.lt_u (i32.sub {a} (i32.sub (local.get $r4) (i32.const 47))) (i32.const 67)))
          (br_if $slow (i32.eqz (i32.and (i32.const {mode})
            (i32.load8_u offset={L.PAGEMAP} (i32.shr_u {a} (i32.const 12))))))""")
    return '',code.replace(';; POINTER_CHECKS',''.join(guards)),12

def optimize(pc,text,n):
    if pc==0x4085d0:return select_words()
    # Track fixed offsets from the incoming registers. Retire a register
    # on any write, including subregisters and implicit destinations. ESP
    # can still be tracked through constant frame adjustments.
    bases={R.EAX+j:0 for j in range(8)}
    offsets={}
    counts={}
    for i in L.decode(pc,4096):
        if i.ip>=pc+2048:break
        name=L.NAMES[i.mnemonic]
        base=i.memory_base
        if base in bases and not i.memory_index and i.segment_prefix==R.NONE and name not in ('pop','lea'):
            off=i.memory_displacement
            if off>=2**31:off-=2**32
            offsets[i.ip]=(base,bases[base]+off,L.addr(i))
            counts[base]=counts.get(base,0)+1
        written={RegisterExt.full_register32(r.register) for r in factory.info(i).used_registers()
                 if r.access not in (OpAccess.READ,OpAccess.COND_READ)}
        if R.ESP in bases:
            if name in ('push','pop','call','ret') and not (name=='pop' and i.op0_register in (R.ESP,R.SP)):
                written.discard(R.ESP)
                bases[R.ESP]+=i.stack_pointer_increment
            elif i.op0_register==R.ESP and i.op0_kind==K.REGISTER and name in ('add','sub') and i.op1_kind in (K.IMMEDIATE8TO32,K.IMMEDIATE32):
                k=i.immediate(1)&0xffffffff
                if k>=2**31:k-=2**32
                written.discard(R.ESP)
                bases[R.ESP]+=k if name=='add' else -k
        for reg in written:bases.pop(reg,None)
        if i.flow_control:break
    if not any(n>=4 for n in counts.values()):return
    check=L.check
    spans={}
    def folded(i,a,bits,write=False):
        base,off,expr=offsets.get(i.ip,(None,None,None))
        if a!=expr or counts[base]<4:return check(i,a,bits,write)
        spans.setdefault(base,[]).append((off,off+bits//8-1,2 if write else 1))
        return expr
    L.check=folded
    try:
        fast=L.block(pc)[0]
    finally:
        L.check=check
    count=sum(map(len,spans.values()))
    if count<4:return
    # A range spans at most two pages. Verify both before any guest
    # effects. The original block handles every failing guard in order.
    guards=[]
    page=lambda ptr:f'(i32.load8_u offset={L.PAGEMAP} (i32.shr_u {ptr} (i32.const 12)))'
    for base,ranges in spans.items():
        lo=min(a for a,b,m in ranges)
        hi=max(b for a,b,m in ranges)
        if hi-lo>=4096:return
        mode=0
        for _,_,m in ranges:mode|=m
        reg=L.get(L.reg(base))
        start=L.add(reg,L.c(lo))
        end=L.add(reg,L.c(hi))
        guards.append(f"""(br_if $slow (i32.gt_u {start} {L.c(L.LIMIT-1-(hi-lo))}))
            (br_if $slow (i32.ne (i32.and {L.c(mode)} (i32.and {page(start)} {page(end)})) {L.c(mode)}))""")
    # Use one precise exception exit even if many instructions can fault.
    # Commit the original register values on every trap and normal return.
    loads=[];stores=[];locals_=[]
    for name in [*L.CACHE,*['x'+str(i) for i in range(8)]]:
        g=L.get(name)
        setter=f'(global.set ${name} '
        if setter not in fast and g not in fast:continue
        if name.startswith('x'):
            reg='v'+name
            locals_.append(f'(local ${reg} v128)')
        else:reg='r'+str(L.CACHE.index(name))
        loads.append(L.local(reg,g))
        if setter in fast:stores.append(L.setg(name,f'(local.get ${reg})'))
        fast=fast.replace(g,f'(local.get ${reg})').replace(setter,f'(local.set ${reg} ')
    fast=fast.replace('@@FLUSH@@','').replace('unreachable','(br $trap)')
    save=''.join(stores)
    body=f"""(block $slow {''.join(guards)} {''.join(loads)}
        (block $done (result i32) (block $trap {fast} br $done) {save} unreachable)
        {save} return)"""
    return ''.join(locals_),body,count

def uleb(n):
    return bytes([n]) if n<128 else bytes([128|(n&127)])+uleb(n>>7)
def read(data,p):
    n=0;shift=0
    while True:
        b=data[p];p+=1;n|=(b&127)<<shift
        if b<128:return n,p
        shift+=7
def code(data):
    pos=8
    while pos<len(data):
        n,p=read(data,pos+1)
        if data[pos]==10:return pos,p,p+n
        pos=p+n
    raise ValueError('Missing code section')
def bodies(data):
    _,start,end=code(data)
    count,p=read(data,start)
    for _ in range(count):
        size,q=read(data,p)
        yield data[q:q+size]
        p=q+size
    assert p==end

def linked_entry(pc,slot):
    # Direct branches arrive with the previous dispatch IP. Set it once so
    # both an unlinked table and a C fallback safely re-enter this function.
    return f"""(if (i32.ne (global.get $ip) {L.c(pc)})
            (then (global.set $ip {L.c(pc)})
                  (return_call_indirect (type $block) {L.c(slot)})))"""

def function_index(data,slot):
    # lift.emit emits a single active table segment starting at slot 1.
    pos=8
    while pos<len(data):
        size,p=read(data,pos+1)
        if data[pos]==9:
            if data[p:p+5]!=bytes([1,0,0x41,1,0x0b]):
                raise ValueError('Unexpected dispatch segment')
            count,p=read(data,p+5)
            if not 1<=slot<=count:raise ValueError('Invalid table slot')
            for _ in range(slot):index,p=read(data,p)
            return index
        pos=p+size
    raise ValueError('Missing dispatch segment')

def fold_loop(pc,hot,orig,slots):
    # Long self-loops exceed the normal region size limit. Re-enter the
    # guarded body locally, repeating the preflight as pointers advance.
    # run() accounts for the last iteration. Earlier iterations update
    # fuel and IP exactly where the indirect dispatcher would do so.
    if pc not in L.EDGES or pc not in L.EDGES[pc][1]:
        return hot+orig
    assert 'return' not in orig and hot.count('return')==1
    entry=linked_entry(pc,slots[pc]) if pc==0xbc6ff0 else ''
    return f"""(local $next i32)
        {entry}
        (loop $repeat (result i32)
          (local.set $next (block $one (result i32)
            {hot.replace('return','br $one')} {orig}))
          (if (i32.and (i32.eq (local.get $next) {L.c(pc)})
                (i32.lt_u (i32.add (global.get $steps) (i32.const 1)) (global.get $budget)))
            (then
              (global.set $ip {L.c(pc)})
              (global.set $steps (i32.add (global.get $steps) (i32.const 1)))
              (br $repeat)))
          (local.get $next))"""

def build():
    pcs=[int(x,16) for x in Path('x86/hot.txt').read_text().split()]
    data=base.read_bytes()
    targets=struct.iter_unpack('<I',Path('build/dispatch.bin').read_bytes())
    slots={a:i for i,(a,) in enumerate(targets,1)}
    src=L.preamble(pcs)
    src.append('(global $budget (mut i32) (i32.const 0))')
    changes=[]
    for pc in pcs:
        text,edges,n,error=L.block(pc)
        if pc==0x40a480:
            target=0x4085d0
            assert not error and L.CALLS[pc]==target
            fn=function_index(data,slots[target])
            orig=L.optimize_block(text)+L.chain(target,{target:str(fn)})
            for body in (orig,linked_entry(pc,slots[pc])+orig):
                src.append(f'(func (type $block) {L.LOCALS} {body})')
            changes.append((pc,0))
            continue
        if n<18 or error or any(k in text for k in L.NO_CACHE) or pc in L.CALLS:continue
        result=optimize(pc,text,n)
        if not result:continue
        extra,hot,checks=result
        orig=L.optimize_block(text)
        for body in (orig,extra+fold_loop(pc,hot,orig,slots)):
            src.append(f'(func (type $block) {L.LOCALS} {body})')
        changes.append((pc,checks))
    if not changes:raise ValueError('No hot blocks')
    assembled=list(bodies(bytes(wat2wasm('\n'.join(src)+')'))))
    marker=len(assembled)-2*len(changes)
    replacements={assembled[marker+2*i]:(assembled[marker+2*i+1],item) for i,item in enumerate(changes)}
    # Byte equality verifies exact helper, register, local and code generation
    # compatibility. A grouped function or different build never matches.
    start,p,end=code(data)
    count,_=read(data,p)
    result=bytearray(uleb(count))
    selected=[]
    specialize=access_checks(L,bodies)
    accesses=0
    for i,body in enumerate(bodies(data)):
        if i<marker and body!=assembled[i]:raise ValueError('Different runtime helpers')
        if body in replacements:
            body,info=replacements[body]
            selected.append(info)
        if marker<=i<count-1:
            body,changed=specialize(body)
            accesses+=changed
        result+=uleb(len(body))
        result+=body
    if (0x40a480,0) not in selected:raise ValueError('Vector call did not match the translated image')
    if not accesses:raise ValueError('Missing guest access checks')
    print(accesses,'specialized memory checks')
    with (out/'tuned.tmp').open('wb') as f:
        f.write(data[:start+1]);f.write(uleb(len(result)));f.write(result);f.write(data[end:])
    (out/'tuned.tmp').replace(out/'tuned.wasm')
    print(len(selected),'blocks,',sum(n for _,n in selected),'folded checks')
    (out/'tuned.json').write_text(json.dumps({hex(a):n for a,n in selected}))
if __name__=='__main__':build()
