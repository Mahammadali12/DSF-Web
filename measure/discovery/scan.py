"""PE32 evidence-based CFG inventory. Never lift a tentative boundary implicitly."""
from pathlib import Path
import collections as C, re, struct, hashlib, sys
from iced_x86 import Decoder, FlowControl as F, Mnemonic as M, OpKind as K, Register as R
import pefile, lift
out=Path(sys.argv[1])
exe=Path('Driver.exe')
pe=pefile.PE(str(exe))
base=pe.OPTIONAL_HEADER.ImageBase
# Fail closed if additional executable sections appear in a different build.
section,=[s for s in pe.sections if s.Characteristics & (0x20000000|0x20)]
lo=base+section.VirtualAddress
size=section.Misc_VirtualSize
hi=lo+size
data=section.get_data()[:size]
assert len(data)==size and pe.FILE_HEADER.Machine==0x14c and section.Name.rstrip(b'\0')==b'.text'
mit=lift.Lifter(str(exe))
assert (mit.TVA,mit.TSZ)==(lo,size)
def va(a):return f'{a:08x}'
def inside(a):return lo<=a<hi
def output(name,header):
    f=(out/(name+'.tsv')).open('w')
    print(header.replace(' ','\t'),file=f)
    return lambda *row:print(*row,sep='\t',file=f)
issues=output('issues','address reason source')
evidence=output('evidence','address source site')
eh=output('exception_map','record type target')
refs=output('pointer_candidates','target source site')
links=output('edges','site kind target')
targets=C.defaultdict(set)
candidates=C.defaultdict(set)
pending=C.deque()
def root(a,kind,site=0):
    if not inside(a):
        issues(va(a),'external-root-'+kind,va(site));return
    evidence(va(a),kind,va(site))
    if not targets[a]:pending.append(a)
    targets[a].add(kind)
def candidate(a,kind,site):
    if inside(a):
        refs(va(a),kind,va(site))
        candidates[a].add(kind)
root(base+pe.OPTIONAL_HEADER.AddressOfEntryPoint,'entry')
for sym in pe.DIRECTORY_ENTRY_EXPORT.symbols:
    if not sym.forwarder:root(base+sym.address,'export',sym.ordinal)
iat={i.address:d.dll.decode()+'!'+(i.name.decode() if i.name else '#'+str(i.ordinal)) for d in pe.DIRECTORY_ENTRY_IMPORT for i in d.imports}
image=pe.get_memory_mapped_image()
def unpack(a,n=1):return struct.unpack_from('<%dI'%n,image,a-base)
def word(a):return unpack(a)[0]
cb=pe.DIRECTORY_ENTRY_TLS.struct.AddressOfCallBacks
while cb and word(cb):
    root(word(cb),'tls',cb);cb+=4
run=Path('.bench/all2')
for a in re.findall(r'CreateThread .*?start=0x(\w+)',(run/'run.log').read_text()):
    root(int(a,16),'thread')
# MSVC x86 FuncInfo, UnwindMapEntry, TryBlockMapEntry and HandlerType.
# Require internally consistent state ranges, arrays and executable actions.
def readable(a,n):
    return any(base+s.VirtualAddress<=a and a+n<=base+s.VirtualAddress+min(s.Misc_VirtualSize,s.SizeOfRawData) for s in pe.sections)
infos=set()
for s in pe.sections:
    name=s.Name.rstrip(b'\0').decode()
    if name not in ('.rdata','.data'):continue
    loc=base+s.VirtualAddress
    raw=s.get_data()
    for j,(a,) in enumerate(struct.iter_unpack('<I',raw)):
        if inside(a):candidate(a,name,loc+4*j)
    for m in re.finditer(b'[\x20-\x22]\x05\x93\x19',raw):
        p=loc+m.start()
        if p%4:continue
        try:
            _,states,actions,nt,tries=unpack(p,5)
            if not (0<states<65536 and nt<=states and readable(actions,8*states) and
                    (not nt or readable(tries,20*nt))):raise ValueError()
            items=[]
            for j in range(states):
                prev,target=unpack(actions+8*j,2)
                if prev!=0xffffffff and prev>=j:raise ValueError()
                if target:items.append(('unwind',target))
            for j in range(nt):
                low,high,last,n,handlers=unpack(tries+20*j,5)
                if not (low<=high<=last and n and n<65536 and readable(handlers,16*n)):raise ValueError()
                for k in range(n):items.append(('catch',word(handlers+16*k+12)))
            if any(not inside(t) for _,t in items):raise ValueError()
        except (ValueError,struct.error):
            issues(va(p),'unconfirmed-FuncInfo','magic');continue
        infos.add(p)
        eh(va(p),'FuncInfo',len(items))
        for kind,t in items:
            eh(va(p),kind,va(t));root(t,kind,p)

# Values 1..15 are instruction lengths at starts. No overlapping decode wins
# implicitly. Conflicts keep the earlier evidence and enter issues.tsv.
CONT,TABLE=16,17
mark=bytearray(hi)
decoder=Decoder(32,data,ip=lo)
ends={}                     # explicit non-call successors
jump={}                     # indirect transfers, classified later
icalls={}
branches=C.defaultdict(list)
direct_jumps={}
termination={}
case_starts=set()
tables={}
guarded_start={}
table_ranges=set()
def inst(a):
    decoder.position=a-lo;decoder.ip=a
    return decoder.decode()
def enqueue(t,site,kind):
    if kind=='case':case_starts.add(t)
    links(va(site),kind,va(t))
    if inside(t):
        if not mark[t]:pending.append(t)
        elif mark[t]>=CONT:issues(va(t),'overlap-'+kind,va(site))
    else:issues(va(t),'outside-'+kind,va(site))
def walk():
    while pending:
        p=pending.popleft()
        if mark[p]>=CONT:issues(va(p),'start-conflict','queue')
        while inside(p) and not mark[p]:
            i=inst(p)
            n=i.len
            if i.is_invalid or i.next_ip>hi:
                issues(va(p),'invalid','decoder');break
            if n>1 and any(mark[p+1:p+n]):
                issues(va(p),'overlap-body',str(i));break
            # Padding runs and lone CC stops are never ordinary fallthrough.
            if i.mnemonic==M.INT3 and p not in case_starts and not ('call' in targets.get(p,()) and data[p-lo+1:p-lo+2]==b'\xc3'):
                issues(va(p),'breakpoint-or-padding','stop');break
            mark[p]=n
            if n>1:mark[p+1:p+n]=bytes([CONT])*(n-1)
            f=i.flow_control
            if f==F.CALL:
                if i.op0_kind==K.NEAR_BRANCH32:
                    t=i.near_branch_target
                    if t!=i.next_ip:root(t,'call',p)
                    else:issues(va(p),'call-pop-or-next',va(t))
                    links(va(p),'call',va(t))
                else:issues(va(p),'far-call',str(i))
            elif f==F.INDIRECT_CALL:icalls[p]=str(i)
            elif f in (F.UNCONDITIONAL_BRANCH,F.CONDITIONAL_BRANCH):
                t=i.near_branch_target
                cond=f==F.CONDITIONAL_BRANCH
                ends[p]=(t,i.next_ip) if cond else (t,)
                if cond:branches[t].append(p)
                else:direct_jumps[p]=t
                enqueue(t,p,'conditional' if cond else 'jump')
                if not cond:break
            elif f==F.INDIRECT_BRANCH:
                jump[p]=str(i);ends[p]=();break
            elif i.mnemonic==M.INT3:
                issues(va(p),'explicit-breakpoint','possible resume')
            elif f!=F.NEXT or i.mnemonic==M.HLT:
                termination[p]=str(i)
                if f!=F.RETURN:issues(va(p),'terminal',str(i))
                ends[p]=();break
            elif i.mnemonic in (M.PUSH,M.MOV):
                if i.op0_kind==K.IMMEDIATE32 or i.op1_kind==K.IMMEDIATE32:
                    t=i.immediate32
                    if inside(t):
                        candidate(t,'push' if i.mnemonic==M.PUSH else 'mov',p)
                        after=data[i.next_ip-lo:i.next_ip-lo+8]
                        if i.mnemonic==M.PUSH and (after.startswith(b'\x64\xa1\0\0\0\0') or
                            after.startswith(b'\x64\xff\x35\0\0\0\0')):
                            root(t,'seh-push',p)
                        if i.mnemonic==M.MOV and i.op0_register==R.EAX and data[p-lo-2:p-lo-1]==b'\x6a' and after.startswith(b'\xe8'):
                            root(t,'eh-prolog-candidate',p)
                    if t in infos:eh(va(t),'metadata-load',va(p))
            p=i.next_ip
            if p<hi and mark[p]>=CONT:issues(va(p),'fallthrough-conflict',va(p-n))
def prior(end,count):
    a=end
    for _ in range(count):
        p=a-1
        while p>=lo and mark[p]==CONT:p-=1
        if p<lo or p+mark[p]!=a or not 0<mark[p]<CONT:break
        a=p
    return list(mit.md.disasm(data[a-lo:end-lo],a))
def switch(p):
    # Test both the JA fallthrough and JBE taken paths accepted by the MIT
    # recognizer. A switch range is conditional on that guard, not a claim
    # that unobserved execution cannot jump into the middle of the sequence.
    body=prior(p+mark[p],10)
    for k in range(len(body)-1,-1,-1):
        a=body[k].address
        for end in [a]+[s+mark[s] for s in branches.get(a,())]:
            guard=prior(end,8)
            if not guard:continue
            bound=mit._jt_bound(guard)
            sub=body[k:]
            # Debug-build spill/reload: cmp [ebp-offset],N / ja default /
            # mov reg,[same slot]. No intervening write may change the bound.
            if not bound and len(guard)>=2 and len(sub)>1:
                cmp,j=guard[-2:]
                mov=sub[0]
                if (j.mnemonic=='ja' and j.address+j.size==a and cmp.mnemonic=='cmp'
                    and cmp.operands[1].type==lift.X86_OP_IMM and mov.mnemonic=='mov'
                    and cmp.operands[0].type==mov.operands[1].type==lift.X86_OP_MEM
                    and cmp.operands[0].size==mov.operands[1].size==4
                    and cmp.op_str.split(',')[0]==mov.op_str.split(', ')[1]
                    and cmp.operands[0].mem.base in (lift.X86_REG_EBP,lift.X86_REG_ESP)
                    and mov.operands[0].type==lift.X86_OP_REG):
                    bound=mov.operands[0].reg,cmp.operands[1].imm&0xffffffff,a
                    sub=sub[1:]
            if not bound and len(guard)>=2:
                cmp,j=guard[-2:]
                if (j.mnemonic=='ja' and j.address+j.size==a and cmp.mnemonic=='cmp' and
                    cmp.operands[0].type==cmp.operands[1].type==lift.X86_OP_REG and
                    cmp.operands[0].size==4):
                    # A local constant setup of the upper bound. Do not cross
                    # a branch, a call, or an intervening register definition.
                    reg=cmp.operands[1].reg
                    popped=False
                    for q in reversed(guard[:-2]):
                        if q.mnemonic.startswith('j') or q.mnemonic in ('call','ret'):break
                        if popped:
                            if q.mnemonic=='push' and q.operands[0].type==lift.X86_OP_IMM:
                                bound=cmp.operands[0].reg,q.operands[0].imm&0xffffffff,a
                                break
                            if lift.X86_REG_ESP in q.regs_access()[1]:break
                        if mit._jt_writes(q,lift.R32[reg]):
                            if q.mnemonic=='pop':popped=True;continue
                            if q.mnemonic=='mov' and q.operands[1].type==lift.X86_OP_IMM:
                                bound=cmp.operands[0].reg,q.operands[1].imm&0xffffffff,a
                            break
            if not bound or bound[2]!=a:continue
            jt=mit._jt_table(sub,bound[:2])
            if not jt:continue
            _,addr,dest=jt
            ranges=[(addr,addr+4*len(dest))]
            for ins in body[k:-1]:
                if ins.mnemonic=='movzx' and ins.operands[1].size==1:
                    r=ins.operands[1].mem.disp & 0xffffffff
                    if inside(r) and inside(r+bound[1]):ranges.append((r,r+bound[1]+1))
            if any(any(x not in (0,TABLE) for x in mark[l:h]) for l,h in ranges):
                issues(va(p),'switch-code-overlap',va(addr));return
            if any(any(l<=t<h for l,h in ranges) or mark[t]>=CONT for t in dest):
                issues(va(p),'switch-target-conflict',va(addr));return
            for l,h in ranges:
                mark[l:h]=bytes([TABLE])*(h-l)
                table_ranges.add((l,h))
            guarded_start[p]=a
            tables[p]=(guard[-1].address,addr,dest,ranges)
            ends[p]=tuple(dict.fromkeys(dest))
            for t in ends[p]:enqueue(t,p,'case')
            return
def extra_switch(p,i):
    if i.memory_base!=R.NONE:return
    a=i.memory_displacement
    if not readable(a,4):return
    # A preceding AND supplies a range even in the absence of a cmp.
    seq=prior(p,1)
    if not seq:return
    q=seq[0]
    if q.mnemonic!='and' or q.operands[0].type!=lift.X86_OP_REG or q.operands[1].type!=lift.X86_OP_IMM:return
    if q.reg_name(q.operands[0].reg)!=str(i).split('[')[-1].split('*')[0]:return
    n=q.operands[1].imm+1
    if not 0<n<1024 or not readable(a,n*4):return
    dest=unpack(a,n)
    if not all(inside(t) and mark[t]<CONT for t in dest):return
    if inside(a):
        if any(mark[a:a+4*n]):return
        mark[a:a+4*n]=bytes([TABLE])*(4*n)
        table_ranges.add((a,a+4*n))
    guarded_start[p]=p
    tables[p]=(q.address,a,dest,[(a,a+4*n)])
    ends[p]=tuple(dict.fromkeys(dest))
    for t in ends[p]:enqueue(t,p,'case')
def closure():
    while True:
        walk()
        for p in sorted(jump.keys()-tables.keys()):
            i=inst(p)
            if i.memory_index_scale==4 and i.memory_index!=R.NONE:
                switch(p)
                if p not in tables:extra_switch(p,i)
        if not pending:break
def checkpoint(label):
    print(label,'roots',len(targets),'instructions',sum(mark.count(n) for n in range(1,16)),
          'covered',size-mark.count(0)+lo-mark.count(TABLE),'switches',len(tables),'jumps',len(jump),flush=True)
closure()
checkpoint('primary')
primary=set(targets)
def aligned(a):return a%16==0
def padded(a):return a>lo and data[a-lo-1]==204
def align_op(i):
    return (i.mnemonic==M.NOP or
        (i.mnemonic==M.LEA and i.op0_register==i.memory_base and i.memory_index==R.NONE and not i.memory_displacement) or
        (i.mnemonic==M.MOV and i.op0_kind==i.op1_kind==K.REGISTER and i.op0_register==i.op1_register))
def plausible(a):
    i=inst(a)
    if align_op(i) and a not in candidates:
        if data[a-lo:a-lo+2]!=b'\x8b\xff' or (a+10<=hi and inside(word(a+2)) and inside(word(a+6))):return False
    if re.match(rb'[ -~]{12}',data[a-lo:a-lo+12]):return False
    if a+8<=hi and inside(word(a)) and inside(word(a+4)):return False
    if i.is_invalid or i.mnemonic in (M.INT3,M.HLT):return False
    if i.flow_control==F.NEXT and i.next_ip<hi:
        i=inst(i.next_ip)
    return i.op0_kind not in (K.FAR_BRANCH16,K.FAR_BRANCH32)
def after_return(a):
    for n in (1,3):
        if a-n in termination and mark[a-n]==n:return True
    return False
def address_taken():
    for a in sorted(candidates.keys()-targets.keys()):
        if mark[a] or not plausible(a):continue
        if (padded(a) and (aligned(a) or data[a-lo-2:a-lo]==b'\xcc\xcc')) or after_return(a):
            root(a,'pointer-candidate')
while True:
    address_taken()
    if not pending:break
    closure()
checkpoint('pointers')
recipient=set(targets)
def gaps():
    for m in re.compile(b'\x00+').finditer(mark,lo):
        a,b=m.span()
        while a<b and data[a-lo]==0xcc:a+=1
        if a<b:yield a,b
# MSVC can pack functions with no padding. Scan undecoded spans in
# address order, so calls and earlier fallthrough take priority over
# immediate bytes that happen to look like padding.
def fill():
    added=0
    for l,h in list(gaps()):
        a=l
        while a<h:
            if mark[a]:break
            if not plausible(a):break
            why=None
            if a==lo:why='section-start'
            elif padded(a) and aligned(a):why='padding-candidate'
            elif data[a-lo:a-lo+3]==b'\x55\x8b\xec' and aligned(a):why='frame-prologue'
            elif mark[a-1]==TABLE and aligned(a):why='post-table-candidate'
            elif after_return(a) or padded(a) or any(mark[a-n]==n and (a-n in direct_jumps or a-n in jump) for n in range(2,8)):
                if a in candidates:why='adjacent-pointer'
                elif data[a-lo:a-lo+3]==b'\x55\x8b\xec':why='frame-prologue'
                elif aligned(a) or h-a>=16:why='adjacent-candidate'
            if not why and a in candidates and ('.rdata' in candidates[a] or '.data' in candidates[a]):
                why='adjacent-pointer'
            if not why:break
            root(a,why);walk();added+=1
            if not mark[a]:break
            while a<h and mark[a]:a+=1
            while a<h and data[a-lo]==204:a+=1
    return added
for _ in range(10):
    if not fill():break
    closure()
checkpoint('residual')
address_taken()
closure()
# Unbounded indexed jumps: possible labels from consecutive .text pointers.
# Do not infer a table extent, remove them from the unresolved set, or
# promote the labels into standalone functions.
hints=output('possible_cases','site slot target')
provisional={}
def hints_for(p):
    i=inst(p)
    if i.memory_base!=R.NONE or i.memory_index==R.NONE or i.memory_index_scale!=4:return
    a=i.memory_displacement
    if not inside(a):return
    if not inside(word(a)) and a+12<=hi and inside(word(a+4)) and inside(word(a+8)):
        issues(va(a),'possible-biased-table',va(p))
        a+=4
    # Some backward-copy loops use negative indices, with the encoded
    # displacement pointing at the last slot. Enumerate these as hints too.
    while a-4>=lo and not any(mark[a-4:a]) and inside(word(a-4)):a-=4
    ts=[]
    while a+4<=hi and inside(word(a)):
        if any(mark[a:a+4]):
            issues(va(a),'possible-table-code-alias',va(p))
        t=word(a)
        hints(va(p),va(a),va(t))
        if mark[t]<CONT:
            ts.append(t)
            if not mark[t]:pending.append(t)
        a+=4
    if ts:provisional[p]=tuple(dict.fromkeys(ts))
visited=set()
while True:
    extra=jump.keys()-tables.keys()-visited
    if not extra:break
    for p in sorted(extra):hints_for(p)
    visited.update(extra)
    closure()
address_taken()
closure()
checkpoint('possible-cases')

(out/'map.bin').write_bytes(mark[lo:])
def kind(p):
    i=inst(p)
    if i.op0_kind==K.REGISTER:return 'register'
    if i.memory_base==R.NONE and i.memory_index==R.NONE:
        return 'IAT' if i.memory_displacement in iat else 'absolute'
    if i.memory_index_scale==4 and i.memory_index!=R.NONE:return 'indexed'
    return 'memory'
print('jump classes',C.Counter(kind(p) for p in jump.keys()-tables.keys()))

# Block ownership. No interval [entry,next entry) assumption. A path may
# reach multiple roots or belong to multiple CFGs. Keep those cases visible.
def start(p):return inside(p) and 0<mark[p]<CONT
def joined(seq):return ','.join(map(va,sorted(seq)))
case_labels={t for _,_,dest,_ in tables.values() for t in dest}
case_labels.update(t for dest in provisional.values() for t in dest)
demoted={a for a in targets.keys() & case_labels if targets[a]<={
    'adjacent-candidate','frame-prologue','padding-candidate','post-table-candidate'}}
print('case labels excluded from heuristic roots',len(demoted))
roots={a for a in targets if start(a)}-demoted
for a in sorted(targets.keys()-roots):issues(va(a),'rejected-root',','.join(sorted(targets[a])))
heads=set(roots)
for p,ts in ends.items():
    heads.update(t for t in ts if start(t))
for ts in provisional.values():heads.update(t for t in ts if start(t))
blocks={}
siteblock={}
for a in sorted(heads):
    p=a
    while True:
        if p in jump or p in icalls:siteblock[p]=a
        b=p+mark[p]
        if p in ends or b in heads or not start(b):break
        p=b
    successors=ends.get(p,(b,))
    if p in provisional and p not in tables:successors=provisional[p]
    blocks[a]=(b,p,successors)
owners=C.defaultdict(list)
funcs=output('functions','entry evidence discovery blocks reachableBytes indirectJumps')
cross=output('boundary_edges','fromBlock instruction target type')
shared=output('shared_blocks','start endExclusive owners')
blockfile=output('blocks','start endExclusive last successors owners')
bucket=C.Counter()
for a in sorted(roots):
    stack=[a];seen=set();nb=nj=0
    while stack:
        x=stack.pop()
        if x in seen:continue
        seen.add(x)
        owners[x].append(a)
        b,p,ts=blocks[x]
        nb+=b-x
        nj+=int(p in jump)
        for t in ts:
            if t in heads and (t not in roots or t==a):stack.append(t)
    tier='initial' if a in primary else 'pointers' if a in recipient else 'residual'
    source=targets[a]
    role=('entry/export/TLS/thread' if source & {'entry','export','tls','thread'} else
          'handler/funclet' if source & {'catch','unwind','seh-push','eh-prolog-candidate'} else
          'call' if 'call' in source else 'pointer' if source & {'pointer-candidate','adjacent-pointer'} else 'heuristic')
    bucket[role]+=1
    funcs(va(a),','.join(sorted(source)),tier,len(seen),nb,nj)
nshared=sharedbytes=crosscount=0
for a,(b,p,ts) in blocks.items():
    own=joined(owners[a])
    blockfile(va(a),va(b),va(p),','.join(map(va,ts)),own)
    if len(owners[a])>1:
        nshared+=1;sharedbytes+=b-a;shared(va(a),va(b),own)
    for t in ts:
        if t in roots:
            crosscount+=1
            cross(va(a),va(p),va(t),'tail-or-shared' if p in direct_jumps else 'branch-or-fallthrough')
# Every selected instruction must be accounted for by the block partition.
covered=sum(i*mark.count(i) for i in range(1,16))
assert covered==sum(b-a for a,(b,_,_) in blocks.items())
assert len(siteblock)==len(jump)+len(icalls)
print('image',hashlib.sha256(exe.read_bytes()).hexdigest(),'section',section.Name.rstrip(b'\0'),va(lo),va(hi),'exclusive',size)
print('accepted starts',len(roots),'roles',dict(bucket),'rejected',len(targets)-len(roots))
print('blocks',len(blocks),'shared blocks',nshared,'shared bytes',sharedbytes,'cross-root edges',crosscount,
      'unowned blocks',sum(not owners[a] for a in blocks))
print('EH records',len(infos),'thread starts',len({a for a in roots if 'thread' in targets[a]}))
# Keep all transfers, including IAT thunks and the full guarded case sets.
header='site encoding operand class owners evidence'
alljump=output('indirect_jumps',header)
unresolved=output('unresolved_jumps',header)
allcall=output('indirect_calls',header)
switches=output('switches','site guard table ranges destinationsInOrder')
# Some merged dispatch blocks are also entered by another branch. Retain
# the bounded path's case edges but report the site as unresolved.
incoming=C.defaultdict(set)
for a,ts in ends.items():
    for t in ts:incoming[t].add(a)
for a,ts in provisional.items():
    for t in ts:incoming[t].add(a)
counts=C.Counter()
for p in sorted(jump.keys()|icalls.keys()):
    i=inst(p)
    category=kind(p)
    detail='runtime target'
    if p in tables:
        g,addr,dest,ranges=tables[p]
        switches(va(p),va(g),va(addr),','.join(va(l)+'-'+va(h) for l,h in ranges),','.join(map(va,dest)))
        category='guarded-table'
        detail='guard='+va(g)+' table='+va(addr)
        x=guarded_start[p]
        other=set()
        while x<=p:
            assert start(x)
            other.update(incoming.get(x,set())-{g})
            if x in roots:other.add(x)
            x+=mark[x]
        # The switch body may also be reached by falling through into the
        # taken target of JBE. Preserve such entries for runtime review.
        if g+mark[g]!=guarded_start[p]:
            x=guarded_start[p]-1
            while mark[x]==CONT:x-=1
            if start(x) and x not in ends:other.add(x)
        if other:
            category='alternate-entry'
            detail+=' additional-incoming='+joined(other)
    elif category=='IAT':detail=iat[i.memory_displacement]
    elif p in provisional:detail='unproven extent, see possible_cases.tsv'
    row=(va(p),data[p-lo:i.next_ip-lo].hex(),str(i),category,joined(owners[siteblock[p]]),detail)
    if p in icalls:allcall(*row);continue
    alljump(*row);counts[category]+=1
    if category not in ('IAT','guarded-table'):unresolved(*row)
print('indirect calls',len(icalls),'indirect jumps',len(jump),'classes',dict(counts),
      'unresolved jumps',len(jump)-counts['IAT']-counts['guarded-table'])
residual=output('residual_ranges','start endExclusive bytes class')
undecoded=output('residual_ff','opcode candidate rangeStart rangeEnd context')
spans=C.Counter()
for m in re.compile(b'\x00+').finditer(mark,lo):
    l,h=m.span()
    def segment(a,b,label):
        if a>=b:return
        spans[label]+=b-a;residual(va(a),va(b),b-a,label)
    a,b=l,h
    while a<b and data[a-lo]==204:a+=1
    while b>a and data[b-lo-1]==204:b-=1
    segment(l,a,'possible-CC-padding');segment(b,h,'possible-CC-padding')
    if a==b:continue
    p=a
    i=inst(p)
    if i.mnemonic==M.JMP and i.near_branch_target==b:p=i.next_ip
    while p<b:
        i=inst(p)
        if not align_op(i):break
        p=i.next_ip
    segment(a,b,'possible-alignment' if p==b else 'unknown')
    for q in range(a,b):
        if data[q-lo]==255 and inst(q).flow_control==F.INDIRECT_BRANCH:
            undecoded(va(q),str(inst(q)),va(a),va(b),'alignment' if p==b else 'unclassified')
print('unique instruction bytes',covered,'percent',round(100*covered/size,6),
      'table bytes',mark.count(TABLE),'remaining',dict(spans))
assert sum(spans.values())+covered+mark.count(TABLE)==size
status=output('pointer_status','address sources status')
for a,ev in sorted(candidates.items()):
    status(va(a),','.join(sorted(ev)),'root' if a in roots else 'instruction' if start(a) else
           'interior' if mark[a]==CONT else 'table' if mark[a]==TABLE else 'unknown')
# External observations are cross-checks, never independent entry evidence.
miss=output('observation_misses','source address mapValue')
for name in ('counts.tsv','roots.txt','observed.txt'):
    if name=='counts.tsv':
        addresses=[int(x[1],16) for x in (line.split() for line in (run/name).read_text().splitlines()) if x[3]=='Driver']
    else:addresses=[int(x,16) for x in (Path('driver-wasm-port/tools')/name).read_text().split()]
    missing={a for a in addresses if not start(a)}
    for a in sorted(missing):miss(name,va(a),mark[a] if inside(a) else '-')
    print(name,'unique',len(set(addresses)),'missing',len(missing))
