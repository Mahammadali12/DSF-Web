"""Integer patterns preserve signed zero and NaN payloads through both ABIs."""
import itertools,random,struct
def patterns(w):
    f,e=(23,8) if w==32 else (52,11)
    sign=1<<(w-1)
    inf=((1<<e)-1)<<f
    one=((1<<(e-1))-1)<<f
    return {'+0':0,'-0':sign,'negative':sign|one,'+inf':inf,'-inf':sign|inf,
            'qnan':inf|(1<<(f-1))|0x123,'snan':inf|0x456,'-snan':sign|inf|7,
            'denormal':1,'-denormal':sign|1,'last_sub':(1<<f)-1,'small':1<<f,
            'large':inf-1,'one':one,'exact':one+(2<<f),'inexact':one+(1<<f),
            'three':one+(3<<(f-1)),'next':one+1,'-large':sign|inf-1}
def cases():
    yield 'reset87','init',0x27f,0
    for w in (32,64):
        vals=patterns(w)
        for name,x in vals.items():
            for op in ('load','sqrt','reciprocal'):
                yield op+str(w),name,x,0
        for (a,x),(b,y) in itertools.product(vals.items(),repeat=2):
            for op in ('div','reverse','popdiv','revreg'):
                yield op+str(w),a+'/'+b,x,y
    v=patterns(64)
    for a,b in [('large','denormal'),('denormal','large'),('large','small'),('small','large'),
                ('large','inexact'),('small','three'),('denormal','inexact')]:
        for op in ('wide_sqrt','wide_ratio','wide_double_div'):
            yield op,a+'/'+b,v[a],v[b]
    for name,x in v.items():yield 'narrow',name,x,0
    # Just below, on and above rounding thresholds at binary32 storage.
    for tag,x in [('normal',2.**-126-2.**-150),('tininess',2.**-126-2.**-151),('ulp',1.+2.**-24),
                  ('tiny',2.**-150),('overflow',2.**128-2.**103)]:
        bits=struct.unpack('<Q',struct.pack('<d',x))[0]
        for delta in (-1,0,1):
            for sign in (0,1):
                yield 'narrow',f'{tag}_{delta}_{sign}',(bits+delta)|(sign<<63),0
    for name,x in v.items():yield 'fast_mix',name,x,0
    for op in ('chain_root','chain_div','chain_rev','fast_root','fast_div','fast_rev'):
        yield op,'two,three',v['inexact'],v['three']
    # Two groups share the FPU between calls. Clear only where specified.
    for seq in ('clean','sticky'):
        yield 'clear87',seq+':clear',0,0
        if seq=='sticky':yield 'sqrt64',seq+':seed',v['inexact'],0
        yield 'reciprocal64',seq+':zero',0,0
        yield 'reciprocal64',seq+':negative',v['negative'],0
    yield 'clear87','final:after',0,0
    rng=random.Random(87)
    for w in (32,64):
        for j in range(1024):
            x,y=rng.getrandbits(w),rng.getrandbits(w)
            for op in ('sqrt','div','reverse','reciprocal'):
                yield op+str(w),f'r{j}',x,y
            if w==64:yield 'narrow',f'r{j}',x,0
