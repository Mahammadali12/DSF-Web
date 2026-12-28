"""Synthetic mixed bodies. No PE names, addresses, or linker metadata."""
import sys
sys.path.insert(0,'measure/full')
import fast

def test(raw,lines,ok):
    ins={i.ip:i for i in fast.Decoder(32,bytes.fromhex(raw))}
    try:
        body,n=fast.specialize(ins,list(zip(ins,lines,strict=True)),'double',True)
    except fast.Strict:
        assert not ok
        return
    assert ok and n==1
    call=next(s for s in body.values() if 'invoke(' in s)
    assert call.index('return UNWIND;')<call.index('LR_FF;')<call.index('c->top || t->x87_busy || c->fcw!=639u')
    assert 'return tail(t,' in call
load='{FX_CANCEL();FPUSH(0.0);}'
store='{FX_COPY(0);FPOP();}'
call='if(invoke(t,0u,0u,0u))return UNWIND;LR_FG;LR_FF;'
test('d9ee ddd8 e800000000 c3',[load,store,call,';'],True)
test('d9ee e800000000 ddd8 c3',[load,call,store,';'],False)
test('d9ee ddd8 ffd0 c3',[load,store,';', ';'],False)
test('d9ee ddd8 d928 e800000000 c3',[load,store,'{FX_CONTROL(MR16(0));}',call,';'],False)
for bits in [16,32]:
    stmt=f'{{FX_OP(0,fx_integer_load(MR{bits}(x),{bits}),FX_QUOTIENT,0);}}'
    lowered,n=fast.lower(stmt,1,'double',True)
    assert n==1 and f'int{bits}_t' in lowered and '/' in lowered
    try:fast.lower(stmt,1,'float',True)
    except fast.Strict:pass
    else:raise AssertionError('lossy integer narrowing')
print('empty call guard, live slot, unknown call, CW change and signed integer operands passed')
# A single escaping ST value is materialized before the return only in
# PC53 clones. Ordinary leaves and other shapes remain conservative.
def shape(raw,lines,ok,typ='double'):
    ins={i.ip:i for i in fast.Decoder(32,bytes.fromhex(raw))}
    try:out,n=fast.specialize(ins,list(zip(ins,lines,strict=True)),typ,True,True)
    except fast.Strict:
        assert not ok
        return
    assert ok
    return list(out.values())
assert shape('d9ee c3',[load,';'],True)[1]=='FPUSH(s0);;'
shape('d9ee c3',[load,';'],False,'float')
shape('d9ee d9ee c3',[load,load,';'],False)
shape('eb01 90 c3',[';']*3,True)
shape('eb01 40 c3',[';']*3,False)
shape('d9ee 0f0b',[load,'fault(0,0,0);'],False)
shape('0f0b',['fault(0,0,0);'],True)
print('scalar result, excess depth, unreachable padding and trap state checks passed')
