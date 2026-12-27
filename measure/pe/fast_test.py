"""Acceptance and rejection tests for the closed-image lowering pass."""
import sys
from pathlib import Path
sys.path.insert(0,'measure/full')
from fast import safe_image,specialize,Strict,Decoder
from trials import d

for raw in ('df e0','dd 38','d9 30','dd 30','0f ae 00','0f ae 20','9b','d8 d1'):
    assert not safe_image(bytes.fromhex(raw)),raw
assert safe_image(bytes.fromhex('d9 28 d9 ee dd d8 c3'))
def check(raw,ok):
    ins={i.ip:i for i in Decoder(32,bytes.fromhex(raw))}
    lines=[(p,{'fldz':'{FX_CANCEL();FPUSH(0.0);}','fstp':'{FX_COPY(0);FPOP();}'}.get(
        str(i).split()[0],';')) for p,i in ins.items()]
    try:specialize(ins,lines,'float',True)
    except Strict:assert not ok,raw
    else:assert ok,raw
check('d9ee ddd8 c3',True)
check('d9ee ddd8 75fa c3',True)
check('d9ee c3',False)                 # live ST at return
check('ddd8 c3',False)                 # underflow
check('d9ee '*9+'ddd8 '*9+'c3',False)  # overflow
check('d9ee 75fc ddd8 c3',False)       # changing loop depth
check('d9ee d928 ddd8 c3',False)       # FLDCW
check('d9ee ffd0 ddd8 c3',False)       # unknown call
check('d9ee dfe0 ddd8 c3',False)       # FNSTSW
source=(d/'fast/code0000.c').read_text()
assert source.count('if(!c->top && !t->x87_busy)')==1
for cw in (127,639):assert f'if(c->fcw=={cw}u)return relaxed{cw}_' in source
assert source.count('lhs=')>=1
print('observer, stack shape, control change, call and generated guard checks passed')
