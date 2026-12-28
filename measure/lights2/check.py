"""24 reference captures per target. Keep failures and all frame metrics."""
from original import d,trial,compare
import sys,numpy as np,re
import browser as b
b.page=b.page.replace('parts:[],','parts:[], split:[],').replace('status,output,samples','status,output,split:this.split,samples')

def metrics(label):
    with (d/(label+'.csv')).open('w') as log:
        print('frame,vertices,geometry_equal,over_3_pixels,fraction,mae,peak',file=log)
        for f,((a,x),(c,y)) in enumerate(zip(compare.records(d/'original.bin'),
                              compare.records(d/(label+'.bin')),strict=True)):
            z=np.abs(x.astype('i2')-y)
            bad=z.max(axis=1)>3
            print(f,sum(len(q)//8 for q in a),int(a==c),bad.sum(),bad.mean(),z.mean(),z.max(),sep=',',file=log)
    compare.compare(label)

def check(mode,target):
    label=target+'-'+mode
    if target=='native':
        trial.trial(label,768,17,24,1,exe=mode+'.exe')
        (d/'capture.bin').replace(d/(label+'.bin'))
        line,=re.findall(r'^PATHS (.+)$',(d/(label+'.log')).read_text(),re.M)
        print(label,'PATHS',*map(lambda x:int(x,16),line.split()))
    else:
        # Run the all-frame metrics before applying compare's fail-fast checks.
        b.compare=lambda _:None
        b.browser(mode,label,True,24)
    metrics(label)
if __name__=='__main__':
    for target in sys.argv[1:]:
        for mode in ('strict','fast'):check(mode,target)
