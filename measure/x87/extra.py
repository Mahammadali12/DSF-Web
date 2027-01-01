"""Compare additional status observations and two suspended guest threads."""
import subprocess as sp
from cases import patterns
from toolchain import d

d=d/'extended'
ids=(d/'ids').read_text().splitlines()
v=patterns(64)
def call(name,a=0,b=0,thread=0):
    return f'{ids.index(name)+(thread<<16)} {a:x} {b:x} 1\n'
def run(cmd,rows):
    result=sp.check_output(cmd,text=True,input=''.join(rows)).splitlines()
    assert len(result)==len(rows)
    return result

reset=call('reset87',0x27f)
seed=call('sqrt64',v['inexact'])
rows=[]
for name in ('recompute','multiple','discard','clear_pending','env','save','initialize'):
    for a,b in [('inexact','three'),('three','inexact'),('exact','three'),('one','+0')]:
        rows.extend([reset,call(name,v[a],v[b])])
# Include changes of path, exceptional operands and bounded exponents.
for prefix in ('chain_','fast_'):
    for op in ('root','div','rev'):
        for num in ('inexact','three','negative','denormal','+0','+inf','snan'):
            for den in ('+0','snan','three','next','negative'):
                rows.extend([reset,seed,call(prefix+op,v[num],v[den])])
        for exponent in (-25,-24,23,24,25):
            rows.extend([reset,seed,call(prefix+op,v['three'],(1023+exponent)<<52)])
# The audio deadline check stores a float without popping, then compares
# the original extended value with zero. Probe adjacent Int64s separately.
for a in (0,1,2**53,2**53+1,2**63-1,2**63,2**63+1,2**64-1):
    for b in (a,(a+1)%2**64,(a-1)%2**64):
        rows.extend([call('reset87',0x37f),call('compare_int',a,b)])
for a in ('one','negative','+0','denormal','snan','+inf'):
    for b in ('three','+0','negative','+inf','denormal'):
        for op in ('compare_zero','compare_quiet'):
            rows.extend([call('reset87',0x37f),call(op,v[a],v[b])])
for a in (0,1,2**53+1,2**63-1,2**63,2**63+1,2**64-1):
    for b in ('three','+0','negative','+inf','denormal'):
        rows.extend([call('reset87',0x37f),call('negate_product',a,v[b])])
        rows.extend([call('reset87',0x37f),call('absolute_quotient',a,v[b])])
# 0xc8d2b0 through the reciprocal and float store at 0xc8d2e8.
import struct
for hz in range(24001):
    args=int.from_bytes(struct.pack('<ff',hz,3.1415927410125732),'little')
    rows.extend([call('reset87',0x37f),call('filter_cutoff',args,48000)])
    args=int.from_bytes(struct.pack('<ff',hz,6.2831854820251465),'little')
    rows.extend([call('reset87',0x37f),call('audio_trig',args,48000)])
# Both coefficient stores from the audio curve at 0xcc89c0.
for a in range(1,24001,31):
    for b in (0.5,1,10,128,1000,12000):
        args=int.from_bytes(struct.pack('<ff',a,b),'little')
        rows.extend([call('reset87',0x37f),call('audio_curve',args,48000)])
for a in ('+0','one','negative','denormal','snan','+inf'):
    for b in ('+0','negative','three','denormal','+inf'):
        rows.extend([call('reset87',0x37f),call('examine',v[a],v[b])])
for a in (0,1,3,5,7,23,2**53+1,2**63-1,2**63,2**64-5):
    for b in (0.,1.,2.,3.,-7.,0.25,2.**-40,2.**-80):
        bits=int.from_bytes(struct.pack('<d',b),'little')
        for name in ('reduce_trunc','reduce_nearest'):
            rows.extend([call('reset87',0x37f),call(name,a,bits)])
# Check both C1 directions in the saved status, including a pending
# upward round immediately before the implicit initialization.
ten=0x4024000000000000
for x in ('inexact','three'):
    rows.extend([reset,call('save',v[x],ten)])
oracle=[d/'hardware/test']
expected=run(oracle,rows)
assert [expected[i].split()[1] for i in (-3,-1)]==['3a20','3820']
print('recompute',expected[1])
print('clear_pending',expected[25])
print('env',expected[33])
print('save',expected[41])
print('initialize',expected[49])
assert expected[1].split()[1:4]==['3a20','3a00','3a20']
assert expected[25].split()[1]=='3a00'
assert expected[33].split()[1:3]==['3a20','3a20']
assert expected[41].split()[1:]==['3820','037f','0000','0000','0000']
assert expected[49].split()[1:]==['037f','0000','0000','0000','0000']
# Two independent hardware traces. Switch between guest contexts inside
# one process/module before either guest observes its pending direction.
thread_rows=[]
for tid,num in enumerate(('inexact','three')):
    hardware=run(oracle,[reset,call('hold',v[num]),call('observe')])
    print('thread',tid,hardware[-1])
    assert hardware[-1].split()[1]==['3a20','3820'][tid]
    thread_rows.append(list(zip([call('reset87',0x27f,thread=tid),
        call('hold',v[num],thread=tid),call('observe',thread=tid)],hardware)))
for j in range(3):
    for tid in range(2):
        row,ref=thread_rows[tid][j]
        rows.append(row)
        expected.append(ref)
for target,cmd in [('native',[d/'after/test']),('wasm',['node','measure/x87/node.js',d/'after/test.wasm'])]:
    data=run(cmd,rows)
    bad=[(i,ids[int(rows[i].split()[0])&65535],x,y) for i,(x,y) in enumerate(zip(expected,data)) if x!=y]
    print(target,'checkpoints',len(data),'mismatches',len(bad))
    assert not bad,bad[:5]
