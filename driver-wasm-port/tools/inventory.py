"""PE metadata, reference signatures, function candidates and recursive control-flow inventory."""
from image import *
from iced_x86 import FlowControl as F, Register as R, OpKind as K, Mnemonic as M
from collections import Counter, defaultdict, deque
import gzip
def api_inventory(meta):
    arity=next(ast.literal_eval(node.value) for node in ast.parse((ROOT/'native-port/gen_imports.py').read_text()).body
               if isinstance(node,ast.Assign) and node.targets[0].id=='ARITY')
    specs={}
    for d in pe.DIRECTORY_ENTRY_IMPORT:
        dll=d.dll.decode().lower().removesuffix('.dll')
        f=ROOT/f'driver-sf-web/boxedwine/runtime/wine-src/dlls/{dll}/{dll}.spec'
        if not f.exists(): continue
        for line in f.read_text().splitlines():
            m=re.match(r'^(\d+|@)\s+(stdcall|cdecl|varargs|thiscall)\s+(?:-[\w=,\-]+\s+)*([\w@?$]+)\(([^)]*)\)',line)
            if not m or '-arch=win64' in line: continue
            ordinal,abi,name,args=m.groups()
            a=args.split()
            sig=dict(abi=abi,params=a,stackBytes=sum(8 if j in ('double','int64') else 4 for j in a),
                     evidence='Wine 11 spec, ABI types only',confidence='medium')
            specs[dll,name]=sig
            if ordinal!='@': specs[dll,'#'+ordinal]=dict(sig,ordinalName=name)
    for imp in meta['imports']:
        d=imp['dll'].lower().removesuffix('.dll')
        n=imp['name']
        sig=specs.get((d,n))
        if not sig:
            count=re.search(r'@(\d+)$',n)
            sig=dict(abi=None,params=None,stackBytes=None,confidence='unknown',evidence=None)
            if count: sig.update(abi='stdcall',stackBytes=int(count[1]),confidence='high',evidence='PE decorated name')
            elif n.startswith('?'): sig.update(abi='thiscall?' if '@@Q' in n else None,evidence='C++ decoration',confidence='low')
            elif n in arity: sig.update(abi='stdcall?',stackBytes=arity[n],evidence='native table',confidence='low')
        imp['signature']=sig
        imp['subsystem']=next((k for k,pattern in {
            'graphics':'d3d|ddraw','audio':'dsound|waveout|midi','input':'xinput|dinput|joystick|key(state|board)',
            'movies':'bink','network':'winhttp|wininet|ws2_|iphlp','modules':'loadlibrary|getprocaddress|freelibrary',
            'threads':'thread|tls|criticalsection|mutex|event|semaphore|waitfor|interlocked',
            'memory':'virtual|heap|alloc|free|mapview','storage':'file|directory|path|seek|read|write',
            'exceptions':'except|unwind|dbghelp','registry':'reg(open|close|query|create|set)',
            'clock':'time|counter|tickcount','window':'user32|winmm','platform':'ubiorbit|dfengine'
        }.items() if re.search(pattern,d+' '+n,re.I)),'other')
def visit(meta):
    seeds={entry:'entry',**{i['va']:'export' for i in meta['exports']}}
    for v in meta['tls']['callbacks']:seeds[v]='tls'
    iat={i['slot']:i for i in meta['imports']}
    # Aligned pointers in non-executable data are candidates only. Some are switch tables.
    refs=defaultdict(list)
    for sec in pe.sections[1:3]:
        for j,(v,) in enumerate(struct.iter_unpack('<I',sec.get_data())):
            if lo<=v<hi: refs[v].append(base+sec.VirtualAddress+4*j)
    for addr in refs:seeds.setdefault(addr,'data pointer')
    for m in re.finditer(b'\xcc\xcc(?:\xcc)*(?=\x55\x8b\xec|[\x53\x56\x57]|\x83\xec|\x81\xec)',read(lo,hi-lo)):
        seeds.setdefault(lo+m.end(),'padding heuristic')
    q=deque(seeds)
    visited=bytearray(hi-lo)
    byname={v:k.lower() for k,v in vars(M).items() if isinstance(v,int)}
    counts=Counter()
    families=Counter()
    stats=Counter()
    sites=defaultdict(list)
    targets=Counter()
    unresolved=[]
    with gzip.open(OUT/'xref.tsv.gz','wt',compresslevel=1) as links, gzip.open(OUT/'blocks.tsv.gz','wt',compresslevel=1) as blocks:
        links.write('site\tkind\ttarget\n')
        blocks.write('start\tendExclusive\tcount\tstop\n')
        while q:
            start=q.popleft()
            if not lo<=start<hi or visited[start-lo]:continue
            stop='span';n=0;end=start
            for i in decode(start,2048):
                if visited[i.ip-lo]:stop='join';break
                if i.is_invalid:unresolved.append([i.ip,'invalid']);stop='invalid';break
                visited[i.ip-lo]=1
                end=i.next_ip;n+=1
                name=byname[i.mnemonic];counts[name]+=1
                if i.is_stack_instruction:stats['stack']+=1
                if i.segment_prefix==R.FS:stats['FS']+=1
                if i.has_lock_prefix:stats['locked']+=1
                if name.startswith('f'):families['x87 mnemonic']+=1
                elif R.XMM0<=i.op0_register<=R.XMM7 or R.XMM0<=i.op1_register<=R.XMM7:families['XMM']+=1
                elif R.MM0<=i.op0_register<=R.MM7 or R.MM0<=i.op1_register<=R.MM7:families['MMX']+=1
                flow=i.flow_control
                if i.memory_base==R.NONE and i.memory_displacement in iat and (i.op0_kind==K.MEMORY or i.op1_kind==K.MEMORY):
                    v=i.memory_displacement; sites[v].append(i.ip)
                    links.write(f'{i.ip:x}\tIAT\t{v:x}\n')
                if flow==F.NEXT:continue
                if flow in (F.CALL,F.CONDITIONAL_BRANCH,F.UNCONDITIONAL_BRANCH):
                    v=i.near_branch_target
                    kind='call' if flow==F.CALL else 'branch'
                    links.write(f'{i.ip:x}\t{kind}\t{v:x}\n')
                    if lo<=v<hi:
                        q.append(v)
                        if flow==F.CALL:targets[v]+=1
                    else:unresolved.append([i.ip,'outside text'])
                    if flow!=F.UNCONDITIONAL_BRANCH:q.append(end)
                    stop=kind
                elif flow in (F.INDIRECT_BRANCH,F.INDIRECT_CALL):
                    if flow==F.INDIRECT_CALL:q.append(end)
                    stop='indirect call' if flow==F.INDIRECT_CALL else 'indirect jump'
                    if not (i.op0_kind==K.MEMORY and i.memory_base==R.NONE and i.memory_index==R.NONE and i.memory_displacement in iat):
                        unresolved.append([i.ip,str(i)])
                        if i.memory_index_scale==4 and i.memory_base==R.NONE and base<=i.memory_displacement<base+len(image):
                            stats['possible table']+=1
                elif flow==F.RETURN:stop='return'
                else:stop='trap or special'
                stats[stop]+=1
                break
            if stop=='span': q.append(end)
            blocks.write(f'{start:x}\t{end:x}\t{n}\t{stop}\n')
    for imp in meta['imports']:imp['xref']=sites[imp['slot']]
    funcs=[]
    starts=sorted(set(seeds)|set(targets))
    for j,v in enumerate(starts):
        why='direct call' if v in targets and seeds.get(v) not in ('entry','export','tls') else seeds[v]
        funcs.append([v,starts[j+1] if j+1<len(starts) else hi,why,'high' if why in ('entry','export','tls') else 'medium' if why=='direct call' else 'low',targets[v],refs[v]])
    for k,o in [('functions',dict(columns=['va','nextCandidateNotEnd','reason','confidence','callSites','pointerSites'],rows=funcs)),('unresolved',unresolved)]:
        with gzip.open(OUT/(k+'.json.gz'),'wt',compresslevel=1) as fd:json.dump(o,fd)
    return dict(instructions=sum(counts.values()),mnemonic=counts,families=families,sites=stats,candidates=len(funcs),
        calls=len(targets),unresolved=len(unresolved),signatureConfidence=Counter(i['signature']['confidence'] for i in meta['imports']))
if __name__=='__main__':
    meta=metadata()
    api_inventory(meta)
    summary=visit(meta)
    (OUT/'pe.json').write_text(json.dumps(meta,indent=2))
    (OUT/'inventory.json').write_text(json.dumps(summary,indent=2))
    print({k:v for k,v in summary.items() if k!='mnemonic'})
