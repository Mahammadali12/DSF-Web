"""Classify exact PCs separately from all provisional owners, including shared blocks."""
import bisect, collections, csv, hashlib, struct, sys
from pathlib import Path
import pefile
a=Path('.bench/4a')
out=Path('.bench/sites')
def rows(p):return csv.DictReader(p.open(),delimiter='\t')
pe=pefile.PE('Driver.exe',fast_load=True)
assert hashlib.sha256(Path('Driver.exe').read_bytes()).hexdigest() in (a/'scan.log').read_text()
base=pe.OPTIONAL_HEADER.ImageBase
def byte(pc):return pe.get_data(pc-base,1)[0]
traps={int(r['pc'],16):r for r in rows(Path('.bench/4b/r2/traps.tsv'))}
assert len(traps)==204
blocks=sorted((int(r['start'],16),int(r['endExclusive'],16),tuple(int(o,16) for o in r['owners'].split(','))) for r in rows(a/'blocks.tsv'))
starts=[x[0] for x in blocks]
def owners(pc):
    b=blocks[bisect.bisect_right(starts,pc)-1]
    return b[2] if b[0]<=pc<b[1] else ()
targets=set(traps)
for p,r in traps.items():
    assert owners(p) and byte(p)==int(r['bytes'][:2],16)
    targets.update(owners(p))
with (out/'points.h').open('w') as f:
    for p in sorted(targets):print(f'{{{p}u,{byte(p)}u,0}},',file=f)
observations=collections.defaultdict(set)
for line in Path('.bench/all2/counts.tsv').read_text().splitlines():
    tid,p,n,k=line.split()
    if k=='Driver':observations[int(p,16)].add('all2')
for run in ('cpu','offcpu','waits'):
    for line in Path('.bench',run,'samples').read_text().splitlines():
        if 'perf-' in line:observations[int(line.split()[0],16)].add(run)
for pc in Path('driver-wasm-port/tools/observed.txt').read_text().split():
    observations[int(pc,16)].add('legacy-target')
if len(sys.argv)>1:
    run=Path('.bench')/sys.argv[1]
    log=(run/'run.log').read_text()
    assert f'[probe] armed {len(targets)}' in log and '[CRASH]' not in log
    assert log.splitlines()[-1]=='0'
    frames=list(rows(run/'frames.tsv'))
    assert int(frames[-1]['frame'])==2910
    print('native trace completed',frames[-1])
    hits=list(struct.iter_unpack('<6I',(run/'hits.bin').read_bytes()))
    for pc,tid,eax,ecx,esp,frame in hits:
        assert pc in targets
        observations[pc].add('probe')
    print('first hits',len(hits),'unique',len(set(x[0] for x in hits)),'last frame',max(x[-1] for x in hits))
    with (out/'hits.tsv').open('w') as f:
        for pc,tid,eax,ecx,esp,frame in hits:
            print(f'{pc:08x}',tid,f'{eax:08x}',f'{ecx:08x}',f'{esp:08x}',frame,sep='\t',file=f)
byowner=collections.defaultdict(set)
for pc,ev in observations.items():
    group=owners(pc)
    if len(group)==1:byowner[group[0]].update(ev)
    if pc in group:byowner[pc].update(ev)
stats=collections.defaultdict(collections.Counter)
if len(sys.argv)>1:
    assert all('probe' in observations[o] for p in traps for o in owners(p) if byowner[o])
    print('all observed owners confirmed by native entry probes')
with (out/'sites.tsv').open('w') as f:
    print('pc','assembly','owners','siteEvidence','ownerEvidence','observed','status',file=f,sep='\t')
    for pc,r in traps.items():
        group=owners(pc)
        exact=observations[pc]
        seen=set().union(*(byowner[x] for x in group))
        status='site' if exact else ('owner-only' if seen else 'unobserved')
        stats[status][r['reason']]+=1
        print(r['pc'],r['assembly'],','.join(f'{x:08x}' for x in group),','.join(sorted(exact)) or '-',
              ','.join(sorted(seen)) or '-', 'yes' if seen or exact else 'no',status,file=f,sep='\t')
print('sites',len(traps),'probe points',len(targets))
for s,c in stats.items():print(s,c.total(),dict(c))
