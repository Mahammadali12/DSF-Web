"""Original and both translations vs directly compiled source, two concurrent workers."""
from trials import run,cases,d
import statistics as st,sys
from pathlib import Path
sys.path.insert(0,'measure/x87')
from mode_time import bench,cmd,bits

def timed(command,inputs):
    return run(['taskset','-c','1,2,3',*command],inputs)
def workloads():
    for cw,name in [(0x7f,'single'),(0x27f,'double')]:
        inputs=[case for case in cases if case[0]==cw]*3+[(cw,128,1234)]*12
        times={}
        for label,command in [('original',[d/'original']),('native',[d/'native']),
                              ('lift',['node','measure/pe/workers.js']),
                              ('direct',['node','measure/pe/workers.js',name])]:
            data=timed(command,inputs)
            if label=='original':ref=data
            assert all(x[:2]==y[:2] for x,y in zip(data,ref,strict=True)),label
            ns=[x[2] for x in data[-9:]]
            assert len(set(x[:2] for x in data[-9:]))==1
            times[label]=st.median(ns)
            print(name,label,*data[-1][:2],*ns,'median',times[label],flush=True)
        print(name,'translated/source %.3fx'%(times['lift']/times['direct']))
        # Separately instrument the interval from integrate to raster.
        samples=timed(['node','measure/pe/workers.js','profile'],inputs[-8:])
        assert all(x[:2]==ref[-1][:2] for x in samples)
        print(name,'profile wall ns',*(x[2] for x in samples))
def arithmetic():
    ops=['bench_add','bench_sub','bench_mul','chain_div','chain_rev','chain_root']
    inputs=[(0x7f,op,bits(2.5),bits(3),True) for op in ops]
    for target in ('native','wasm'):
        for (_,op,_),ns in bench(cmd(target),inputs,4096,2048,5):
            print('007f',target,op,*ns,'ns/op %.4f'%(st.median(ns)/131072))
if __name__=='__main__':
    workloads()
    arithmetic()
