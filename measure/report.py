from pathlib import Path
import csv,sys,math
rates=[]
for name in sys.argv[1:]:
    path=Path('.bench')/name
    rows=list(csv.reader((path/'frames.tsv').open(),delimiter='\t'))[1:]
    frames={int(f):(int(t),int(d),int(hz)) for f,t,d,hz in rows}
    start,end=2650,2800
    hz=frames[start][2]
    times=[1000*(frames[f][0]-frames[f-1][0])/hz for f in range(start+1,end+1)]
    fps=len(times)*1000/sum(times)
    draws=sum(frames[f][1] for f in range(start+1,end+1))
    rates.append(fps)
    print(f'{name} ({start},{end}] frames={len(times)} fps={fps:.3f} ms/frame={sum(times)/len(times):.3f} p95={sorted(times)[math.ceil(.95*len(times))-1]:.3f} draws/frame={draws/len(times):.2f}')
if len(rates)>1:
    print(f'FPS spread (max/min - 1) = {100*(max(rates)/min(rates)-1):.3f}%')
