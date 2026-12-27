"""Run identical regparm probes against hardware or one of the lifts."""
import collections,hashlib,random,struct,subprocess as sp,sys
from toolchain import d
from cases import patterns

d=d/'modes'
ids=(d/'ids').read_text().splitlines()
words=[0x7f+(pc<<8)+(rc<<10) for pc in (0,2,3) for rc in range(4)]
v=patterns(64)
def bits(x):return int.from_bytes(struct.pack('<d',x),'little')
def cmd(target):
    if target=='wasm':return ['node','measure/x87/node.js',d/'after/test.wasm']
    return [d/('hardware' if target=='oracle' else 'after')/'test']
def call(name,a=0,b=0,thread=0,n=1):
    return f'{ids.index(name)+(thread<<16)} {a:x} {b:x} {n}\n'
def run(target,rows):
    data=sp.check_output(cmd(target),input=''.join(rows),text=True).splitlines()
    assert len(data)==len(rows)
    return data

def cases(cw):
    rng=random.Random(870)
    values=list(v.values())
    for w in [32,64]:
        samples=list(patterns(w).values())
        pairs=[(a,b) for a in samples for b in samples]
        pairs.extend((rng.getrandbits(w),rng.getrandbits(w)) for _ in range(72))
        if w==64:
            for n in (24,53,64):
                for delta in (-1,0,1):
                    pairs.append((bits(1),bits(2.**-n)+delta))
                    pairs.append((bits(-1),bits(-2.**-n)+delta))
            # Midpoints at the storage precision, with an additional bit
            # beyond the arithmetic precision to distinguish double rounding.
            pairs.extend([(bits(1+2.**-24),bits(2.**-54)),(bits(1),bits(2.**-53)+1)])
        for a,b in pairs:
            ops=['add32','sub32','mul32','div32','sqrt32'] if w==32 else [
                'add','sub','mul','quotient','reverse64','sqrt64','backward','mixed','pops',
                'add80','sub80','mul80','quotient80','root80','wide80']
            for name in ops:yield [call(name,a,b)]
    for x in [0.5,1.5,2.5,2.**-150,2.**-126-2.**-151,2.**-126-2.**-150,
              2.**128-2.**103,1+2.**-24,32767.5,32768.5,2.**31-0.5,2.**63]:
        values.extend(bits(x)+delta+sign for delta in (-1,0,1) for sign in (0,1<<63))
    for a in values:
        for name in ('narrow','int16','int32','int64','trunc87','from16','from32','from64'):
            yield [call(name,a)]
    for sign in (0,0x8000):
        for m,e in [(1,0),(2**63-1,0),(2**63,1),(2**63+1,1),(2**64-1,1),
                    (2**63+1,16383),(2**64-1,16383),(2**64-1,32766),(2**63,32766)]:
            for name in ('extread','extsquare','extadd','extroot','extdiv','observe','istore87'):
                yield [call('extload',m,sign|e),call(name,bits(3))]
    # Full significands on both sides. Include cancellation, overflow,
    # gradual underflow and normal results on opposite sides of a tie.
    for j in range(144):
        ea=rng.choice([0,1,2,16383,32765,32766,rng.randrange(32767)])
        eb=rng.choice([ea,16383,rng.randrange(32767)])
        a=rng.getrandbits(63)|(int(bool(ea))<<63)
        b=rng.getrandbits(63)|(int(bool(eb))<<63)
        if j%5==0:eb=ea;b=a+1
        x=call('extload',a,ea|(rng.getrandbits(1)<<15))
        y=call('extload',b,eb|(rng.getrandbits(1)<<15))
        for op in ('faddp','fsubp','fmulp','fdivp'):
            yield [x,y,call('pair_'+op)]
        yield [call('memint',rng.getrandbits(64),rng.getrandbits(32))]
    for other in words:
        for k in (24,53,63,64):
            for delta in (-1,0,1):
                start=[call('begin87',bits(1),bits(2.**-k)+delta),call('switch87',other)]
                for end in [call('subtract87',bits(1)),call('resume87',bits(2.**-63),bits(3)),
                            call('narrow87',bits(1)),call('observe'),call('istore87')]:
                    yield start+[end]
        yield [call('hold',bits(2)),call('switch87',other),call('observe')]
    for op in ('chain_root','chain_div','chain_rev','fast_root','fast_div','fast_rev',
               'bench_add','bench_sub','bench_mul','bench_float','bench_int'):
        yield [call('sqrt64',bits(2)),call(op,bits(2.5),bits(3))]

def compare(target):
    failures=0
    with (d/(target+'.diff')).open('w') as diff:
        for cw in words:
            rows=[]
            sequences=list(cases(cw))
            for seq in sequences:rows.extend([call('reset87',cw),*seq])
            data=run(target,rows)
            # Alternate guests after FLDCW, with an unspilled extended
            # value live on each simulated stack. Hardware runs separately.
            interleaved=[]
            for tid,word in enumerate([cw,words[(words.index(cw)+5)%12]]):
                seq=[call('reset87',0x37f),call('begin87',bits(1),bits(2.**-63)),
                     call('switch87',word),call('resume87',bits(2.**-30),bits(3))]
                if target=='oracle':interleaved.append((seq,run(target,seq)))
                else:
                    switched=[str(int(r.split()[0])+(tid<<16))+' '+r.split(' ',1)[1] for r in seq]
                    interleaved.append((switched,None))
            tail=[s[0][j] for j in range(4) for s in interleaved]
            rows.extend(tail)
            if target=='oracle':data.extend(s[1][j] for j in range(4) for s in interleaved)
            else:data.extend(run(target,tail))
            file=d/f'{cw:04x}.{target}'
            file.write_text('\n'.join(data)+'\n')
            if target=='oracle':
                print(f'{cw:04x}',len(sequences),'sequences',len(rows),'records',hashlib.sha256(file.read_bytes()).hexdigest())
                continue
            ref=file.with_suffix('.oracle').read_text().splitlines()
            bad=collections.Counter()
            for j,(x,y) in enumerate(zip(ref,data,strict=True)):
                if x==y:continue
                op=ids[int(rows[j].split()[0])&65535]
                bad[op]+=1
                print(f'{cw:04x}',j,op,rows[j-1].strip(),rows[j].strip(),x,'vs',y,file=diff)
            failures+=sum(bad.values())
            print(target,f'{cw:04x}',len(rows),'records',sum(bad.values()),'mismatches',dict(bad))
    return failures
if __name__=='__main__':
    failures=sum(compare(t) for t in sys.argv[1:])
    sys.exit(bool(failures))
