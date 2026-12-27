"""Export measured RGBA and raw absolute RGB deltas, without resampling."""
import sys
from PIL import Image
from compare import d,records,np
def export(label,folder):
    folder=d/'images'/folder
    folder.mkdir(exist_ok=True,parents=True)
    for i,((a,x),(b,y)) in enumerate(zip(records(d/'original.bin'),records(d/(label+'.bin')),strict=True)):
        delta=np.abs(x.astype('i2')-y)
        for k,v in [('original',x),('browser',y),('difference',delta),('difference8x',delta*8)]:
            image=Image.fromarray(v[:,:3].reshape((450,800,3)).clip(0,255).astype('u1'))
            image.save(folder/f'{i:02}-{k}.png')
    print(folder,len(list(folder.glob('*.png'))),'images')
if __name__=='__main__':export(*sys.argv[1:])
