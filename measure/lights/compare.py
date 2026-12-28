import hashlib,struct
import numpy as np
from trial import d,trial

def records(path,frames=24,lights=17,boxes=768):
    with path.open('rb') as file:
        for frame in range(frames):
            quads=[]
            for slot in range(lights):
                n,=struct.unpack('<I',file.read(4))
                assert 0<n<=boxes*3,(frame,slot,n)
                buf=file.read(32*n)
                assert len(buf)==32*n and np.isfinite(np.frombuffer(buf,'<f4')).all()
                quads.append(buf)
            rgba=np.frombuffer(file.read(800*450*4),'u1').reshape((-1,4))
            assert np.ptp(rgba[:,0])>0
            yield quads,rgba
        assert not file.read(1)

def compare(label):
    total=0
    pixels=[]
    ref=d/'original.bin'
    test=d/(label+'.bin')
    for f,((a,x),(b,y)) in enumerate(zip(records(ref),records(test),strict=True)):
        for i,(s,t) in enumerate(zip(a,b,strict=True)):
            total+=len(s)//8
            if s!=t:
                j=next((k for k,(u,v) in enumerate(zip(s,t)) if u!=v),min(len(s),len(t)))//4
                raise AssertionError((label,'geometry',f,i,len(s),len(t),j,
                    np.frombuffer(s,'<f4')[j:j+2],np.frombuffer(t,'<f4')[j:j+2]))
        delta=np.abs(x.astype('i2')-y)
        bad=(delta.max(axis=1)>3).mean()
        mae=delta.mean()
        pixels.append((bad,mae,delta.max()))
        assert bad<=.005 and mae<=.5,(label,'pixel failure',f,bad,mae,delta.max())
    print(label,len(pixels),'frames',total,'identical vertices, worst fraction/MAE/peak',
          *np.max(pixels,axis=0),'sha256',hashlib.sha256(test.read_bytes()).hexdigest(),flush=True)
if __name__=='__main__':
    for mode in ('strict','fast'):
        trial(mode+'-check',768,17,24,1,exe=mode+'.exe')
        (d/'capture.bin').replace(d/(mode+'.bin'))
        compare(mode)
