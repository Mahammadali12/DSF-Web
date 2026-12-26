"""Validate raw browser measurements, write row-level data and an interval plot."""
from pathlib import Path
import math, statistics as st, csv, json, sys, re
base=Path('.bench/stage3')
d=base/sys.argv[1]
wat=(base/'thread.wat').read_text()
func={s.split()[0]:s for s in re.split(r'\n \(func \$',wat)[1:]}
names=dict(re.findall(r'#define FN_(\w+) (\w+)',(base/'entries.h').read_text()))
direct=func[names['matrix']].count('(call $'+names['vector'])
indirect=func['indirect'].count('(call_indirect')
server=func['serve']
assert direct==indirect==4 and '(call_indirect' in server and '(i32.atomic.load' in server
assert '(call $'+names['vector'] in server
assert '(memory.copy' in func['publish']
print('Wasm direct / indirect / server indirect / server atomic loads / publish copies',
      direct,indirect,server.count('(call_indirect'),server.count('(i32.atomic.load'),func['publish'].count('(memory.copy'))
browser=json.loads((d/'browser').read_text())
def stats(name,values):
    a=sorted(values)
    p=lambda v:a[math.ceil(len(a)*v/100)-1]
    print(f'{name:25s} {len(a):6d}',*(f'{x:.6f}' for x in (st.mean(a),p(50),p(95),p(99),max(a),min(a))))
rows=[];pressure=[];sleep=[];bench=[[],[]];rpc=[[],[]];counts=[]
for line in (d/'result').read_text().splitlines():
    key,*v=line.split()
    if key=='fields':keys=v;continue
    x=list(map(float,v))
    if key=='start':assert x==[1,0,direct] and browser['crossOriginIsolated']
    if key=='stress':
        n,locked,atomic,wb,wa,na,nb,spin,back,elapsed=x
        assert n==1000000 and locked==atomic==2*n and min(wb,wa,spin)>0
        print(line)
        print('stress us/round including matrix, nested RPC, locks and correctness checks',elapsed*1000/n)
    if key=='bench':
        trial,mode,calls,t=x
        bench[int(mode)].append(t*1e6/calls)
    if key=='rpc':
        trial,mode,calls,t=x
        rpc[int(mode)].append(t*1e3/calls)
    if key=='combined':print(line)
    if key=='worker':counts.append(int(x[1]));print(line)
    if key=='sleep':sleep.append(x[1])
    if key in ('frame','pressure'):
        r=dict(zip(keys,x,strict=True))
        (rows if key=='frame' else pressure).append(r)
assert len(bench[0])==len(bench[1])==9
print('ns per inner call including amortized lifted caller')
print('metric n mean p50 p95 p99 max min')
stats('direct',bench[0]);stats('indirect',bench[1])
a,b=map(st.median,bench)
print('median ratio',b/a,'delta ns',b-a)
if rpc[0]:
    assert len(rpc[0])==len(rpc[1])==9
    print('us per full round, only remote vector dispatch varied')
    stats('direct RPC',rpc[0]);stats('indirect RPC',rpc[1])
    print('remote median ratio',st.median(rpc[1])/st.median(rpc[0]))
print('browser isolated',browser['crossOriginIsolated'],'long tasks',browser['longTasks'])
trace=[int(r['arena']) for r in csv.DictReader(open('.bench/uploads.tsv'),delimiter='\t')]
assert [r['bytes'] for r in rows]==trace and len(rows)==300
assert counts==[sum(r['worker']==i for r in rows) for i in range(3)]
assert len(pressure)==4 and pressure[-1]['full'] and pressure[-1]['depth']==3
print('bytes',sum(trace),'mean',st.mean(trace),'full',sum(r['full'] for r in rows),
      'max occupancy before write',max(r['depth'] for r in rows),'pressure wait ms',pressure[-1]['reserved']-pressure[-1]['fillEnd'])
print('ms n mean p50 p95 p99 max min')
stats('browser interval',browser['heartbeat'])
if 'active' in browser:
    stats('active browser interval',browser['heartbeat'][browser['active']:])
stats('sleep(1)',sleep)
print('sleep >1.5ms',sum(t>1.5 for t in sleep),'>2ms',sum(t>2 for t in sleep))
for field,start,end,blocked in [
    ('main wake','request','mainWake','mainBlocked'),
    ('Present wake','ack','presentWake','presentBlocked'),
    ('poll latency','submit','pickup',None),
    ('worker -> Present','release','presentStart','jobBlocked'),
    ('render wake','copied','received','renderBlocked')]:
    stats(field,[r[end]-r[start] for r in rows if not blocked or r[blocked]])
for i,r in enumerate(rows):
    assert r['seq']==i+1
    r['overlap']=max(0,min(r['mainEnd'],r['presentEnd'])-max(r['mainStart'],r['presentStart']))
    r['mainWork']=r['mainEnd']-r['mainStart']
    r['presentWork']=r['presentEnd']-r['presentStart']
    r['fill']=r['fillEnd']-r['presentEnd']
    r['copy']=r['copied']-r['reserved']
    r['sync']=r['reserved']-r['fillEnd']+r['published']-r['copied']+r['freed']-r['checked']
    r['ring']=r['sync']+r['copy']
    r['validate']=r['checked']-r['received']
    r['handoff']=r['presentWake']-r['request']
    r['jobWait']=r['presentStart']-r['presentWake']
    r['elapsed']=r['published']-r['request']
for key in ('mainWork','presentWork','overlap','handoff','jobWait','fill','copy','sync','ring','validate','elapsed'):
    stats(key,[r[key] for r in rows])
print('overlap positive',sum(r['overlap']>0 for r in rows),'of',len(rows))
with (d/'timeline.csv').open('w') as fp:
    w=csv.DictWriter(fp,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
# Draw measured intervals on a common clock. Show the first contiguous
# sequence including all three workers and one additional frame.
start=rows[0]['request']
sample=rows[:next(i for i in range(3,len(rows)) if len(set(r['worker'] for r in rows[:i]))==3)+1]
end=sample[-1]['freed']
x=lambda t:155+990*(t-start)/(end-start)
def label(a,b,text,size=14):
    return f'<text x="{a}" y="{b}" font-size="{size}" fill="#20364c">{text}</text>'
svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1190" height="385" font-family="sans-serif"><rect width="100%" height="100%" fill="#fafbfc"/>',
    label(18,30,'Stage 3    ·    Measured intervals from the first request',20)]
for t in range(0,math.ceil(end-start),5):
    a=x(start+t)
    svg.extend([label(a-5,63,f'{t} ms',12),f'<path d="M{a} 72v270" stroke="#d4dfe9"/>'])
for j,name in enumerate(('Main','Present','Worker 0','Worker 1','Worker 2','Ring copy','Render check')):
    svg.append(label(18,100+38*j,name))
def bar(j,a,b,color):
    svg.append(f'<rect x="{x(a)}" y="{83+38*j}" width="{x(b)-x(a)}" height="23" rx="1" fill="{color}"/>')
for r in sample:
    bar(0,r['mainStart'],r['mainEnd'],'#19609c')
    bar(1,r['presentWake'],r['presentStart'],'#e7bd69')
    bar(1,r['presentStart'],r['presentEnd'],'#087e68')
    bar(2+int(r['worker']),r['pickup'],r['release'],'#994773')
    bar(5,r['reserved'],r['copied'],'#725bb2')
    bar(6,r['received'],r['checked'],'#506678')
svg.append(label(18,370,'Gold shows Present waiting for the worker. Blank intervals include polling, payload generation and idle time.'))
(d/'timeline.svg').write_text('\n'.join(svg+['</svg>']))
