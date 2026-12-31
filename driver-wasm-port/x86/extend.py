"""Complete the offline call graph using the project's static PE inventory."""
import hashlib, json, re, struct, sys
from collections import deque
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import lift as L

out=Path('build/x86')
layout=json.loads(Path('build/layout.json').read_text())
assert layout['hash']==L.SHA
data=bytearray(Path('build/cold.bin').read_bytes())
assert hashlib.sha256(data).hexdigest()==layout['cold']['sha256']
known={pc for pc, in struct.iter_unpack('<I',Path('build/dispatch.bin').read_bytes()+data)}
roots=Path('../.bench/4a/functions.tsv')
if roots.exists():
    addresses=[int(line.split()[0],16) for line in roots.read_text().splitlines()[1:]]
else:
    addresses=[]
    # With no inventory, include aligned starts immediately after padding.
    addresses.extend(pc for pc in range(L.lo+16,L.hi,16) if L.read(pc-1,1)==b'\xcc' and L.read(pc,1)!=b'\xcc')
def copy_tables():
    # The CRT copies have two unusual tables. The length dispatch uses
    # negative indices. Alignment dispatch skips slot zero, which overlaps
    # the preceding code. Include both even in prebuilt main modules.
    text=L.read(L.lo,L.hi-L.lo)
    for m in re.finditer(re.escape(bytes.fromhex('ff 24'))+b'[\x85\x8d]',text):
        pc=L.lo+m.start()
        table=L.word(pc+3)
        if not L.lo+28<=table<L.hi-16:continue
        if L.read(pc-2,5)==bytes.fromhex('f7 d9 ff 24 8d'):
            indices=range(0,-8,-1)
        elif L.read(pc-5,8) in (bytes.fromhex('83 e0 03 2b c8 ff 24 85'),bytes.fromhex('83 e0 03 03 c8 ff 24 85')):
            indices=range(1,4)
        else:continue
        targets=[L.word(table+4*i) for i in indices]
        if all(L.lo<=target<L.hi and abs(target-pc)<=4096 for target in targets):
            yield from targets

queue=deque([0x682510,*addresses,0x8641c0,*copy_tables()])
modules=layout['cold']['modules']
first=len(modules)
while queue:
    blocks={}
    offset=len(known)+1
    while queue and len(blocks)<6000:
        pc=queue.popleft()
        if pc in known or not L.lo<=pc<L.hi:continue
        text,edges,count,error=L.block(pc)
        known.add(pc)
        blocks[pc]=(text,count)
        if not error:queue.extendleft(reversed(edges))
    queue.extend(sorted(L.switch_roots()-known))
    L.TABLES.clear()
    if not blocks:break
    blob=L.emit(blocks,{},offset)
    index=len(modules)
    (out/f'cold-{index}.wasm').write_bytes(blob)
    modules.append(dict(offset=offset,count=len(blocks),sha256=hashlib.sha256(blob).hexdigest()))
    data.extend(struct.pack(f'<{len(blocks)}I',*blocks))
    print(index,len(blocks),len(blob),flush=True)
    L.EDGES.clear();L.LOCAL.clear();L.CALLS.clear()
layout['cold']['sha256']=hashlib.sha256(data).hexdigest()
layout['cold']['firstExtra']=first
(out/'cold.bin').write_bytes(data)
(out/'layout.json').write_text(json.dumps(layout))
print('Total',len(known),'offline blocks')
