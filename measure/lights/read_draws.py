"""Check actual framebuffer records from the diagnostic import wrappers."""
from collections import Counter
from dataclasses import dataclass
import numpy as np
from trial import d

names='- clear gradient fan background mask circle fill outline text end'.split()
@dataclass
class Draw:
    frame:int
    number:int
    screen:int
    name:str
    gl:tuple
    texture:tuple
    rect:tuple
    rgb:bytes
    alpha:bytes
    pixels:object
def load(name):
    with (d/name).open('rb') as f:
        while header:=f.read(104):
            info=np.frombuffer(header,dtype='<i4').tolist()
            frame,num,screen,kind,full=info[:5]
            px=None
            if full:px=np.frombuffer(f.read(800*450*4),'u1').reshape(450,800,4)[::-1]
            yield Draw(frame,num,screen,names[kind],tuple(info[5:10]),tuple(info[10:14]),
                       tuple(info[14:18]),header[72:88],header[88:104],px)

if __name__=='__main__':
    win=list(load('wine.draws'))
    import sys
    web=list(load(sys.argv[1] if len(sys.argv)>1 else 'web-draws.bin'))
    for f in (0,5,17):
        pairs=[(a,b) for a,b in zip(win,web,strict=True) if a.frame==f]
        assert all((a.frame,a.number,a.screen,a.name,a.rect)==(b.frame,b.number,b.screen,b.name,b.rect)
                    for a,b in pairs)
        print('frame',f,len(pairs),'checks',dict(Counter(a.name for a,b in pairs)))
        for channel in ('rgb','alpha'):
            diffs=[a for a,b in pairs if getattr(a,channel)!=getattr(b,channel)]
            print(channel,'different',len(diffs),'first',[(x.number,x.name,x.screen) for x in diffs[:1]])
        if f==0:
            states=Counter((a.name,a.gl,b.gl) for a,b in pairs)
            for k,v in states.items():print('GL',*k,v)
        for a,b in pairs:
            if a.pixels is None:continue
            delta=np.abs(a.pixels.astype('i2')-b.pixels)
            print(a.number,a.name,'peak',delta.max(axis=(0,1)),'different',np.any(delta,axis=2).sum(),
                  'over3',np.any(delta>3,axis=2).sum())
            if a.name in ('background','mask'):print('mag min S T',a.texture,b.texture)
            if a.name=='outline':
                x,y,w,h=a.rect
                print('rect',a.rect)
                for z in (a,b):
                    crop=z.pixels[y-2:y+h+3,x-2:x+w+3,:3]
                    line=(crop==[0,82,172]).all(axis=2)
                    rows,cols=np.where(line)
                    print('blue pixels',line.sum(),'rows',Counter(rows-2).most_common(3),'cols',Counter(cols-2).most_common(3))
    if len(sys.argv)>1:
        assert len(win)==len(web) and len(win)>0
        for a,b in zip(win,web,strict=True):
            assert (a.rgb,a.alpha,a.gl)==(b.rgb,b.alpha,b.gl) and not b.gl[-1],(a.frame,a.number)
            if a.pixels is not None:assert np.array_equal(a.pixels,b.pixels)
        print('matched',len(web),'RGB/alpha check pairs and',sum(x.pixels is not None for x in web),'full readbacks')
