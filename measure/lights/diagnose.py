"""Read only already captured records after a comparison failure."""
import numpy as np
from compare import d,records
from hashlib import sha256
for name in ('original','strict','fast','web-strict'):
    print(name,sha256((d/(name+'.bin')).read_bytes()).hexdigest())
print('frame vertices exact_geometry bad_pixels bad_pct mae peak outside_predicted_wrap_difference')
y,x=np.indices((450,800))
repeat=((x//32+y//32)%2)
clamp=((np.minimum(x,63)//32+np.minimum(y,63)//32)%2)
total=0
for f,((a,rgba),(b,other)) in enumerate(zip(records(d/'original.bin'),records(d/'web-strict.bin'),strict=True)):
    n=sum(len(q)//8 for q in a)
    total+=n
    diff=np.abs(rgba.astype('i2')-other)
    bad=diff.max(axis=1).reshape(450,800)>3
    print(f,n,a==b,bad.sum(),round(bad.mean()*100,5),round(diff.mean(),6),diff.max(),
          np.count_nonzero(bad & (repeat==clamp)))
    if f==0:
        i=diff.max(axis=1).argmax()
        print('first peak at',i%800,i//800,rgba[i],other[i])
print('vertices',total)
for mode in ('strict','fast'):
    row,=[s for s in (d/(mode+'-check.log')).read_text().splitlines() if s.startswith('PATHS ')]
    calls,fast,imports=(int(v,16) for v in row.split()[1:])
    print(mode,row,'guest',calls,'relaxed',fast,'other',calls-fast,'other %',round((calls-fast)*100/calls,5),
          'import transitions through BenchFinish',imports)
