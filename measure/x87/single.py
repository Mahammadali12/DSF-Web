"""Differential cases for binary32 arithmetic and its fallback boundaries."""
from modes import bits,call,run,words
from random import Random
import struct

rng=Random(24)
pairs=[]
def widened():
    v=(rng.getrandbits(1)<<31)|(rng.randrange(1,255)<<23)|rng.getrandbits(23)
    return bits(struct.unpack('<f',v.to_bytes(4,'little'))[0])
for i in range(1536):
    a,b=widened(),widened()
    pairs.append((a,b))
    # Discarding a low binary64 bit changes cancellation and tie direction.
    pairs.append((a+1,b))
for e in (-127,-126,-125,-124,-29,-28,-27,-24,0,24,27,28,29,124,125,126,127,128):
    for delta in (-1,0,1):
        x=bits(2.**e)+delta
        for y in (bits(1),bits(-1),bits(1+2.**-23),bits(2.**e)):
            pairs.extend([(x,y),(y,x)])
rows=[]
for i,(a,b) in enumerate(pairs):
    for op in ('add80','sub80','mul80','quotient80','root80','reverse64'):
        rows.append(call('reset87',0x7f))
        if i&1:rows.append(call('sqrt64',bits(2)))
        rows.append(call(op,a,b))
# Wide operands close to halfway points, also under directed rounding.
for cw in words:
    for shift in (23,24,25,29,53):
        for delta in (-1,0,1):
            for op in ('add80','sub80','mul80','quotient80','root80'):
                rows.extend([call('reset87',cw),call(op,bits(1)+delta,bits(2.**-shift)+delta)])
ref=run('oracle',rows)
for target in ('native','wasm'):
    got=run(target,rows)
    diff=[(i,rows[i],x,y) for i,(x,y) in enumerate(zip(ref,got,strict=True)) if x!=y]
    print(target,'single path and guard records',len(rows),'mismatches',len(diff))
    assert not diff,diff[:3]
