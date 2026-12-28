"""Standalone Build 1, three independent trials and no retries."""
from math import ceil
from statistics import fmean
from trial import d,trial
from browser import browser
import re
from hashlib import sha256

N=120

def pct95(seq):
    return sorted(seq)[ceil(.95*len(seq))-1]

def paths(values):
    guest,relaxed,imports=values
    assert 0<relaxed<guest and imports>guest
    print('guest',guest,'relaxed',relaxed,'other',guest-relaxed,
          'other %.4f%%'%((guest-relaxed)*100/guest),'imports',imports)
    return guest,relaxed,imports

def windows(label,exe):
    cpu=trial(label,768,17,frames=N,exe=exe)
    text=(d/(label+'.log')).read_text()
    row,=re.findall(r'^BENCH (.+)$',text,re.M)
    ticks,hz=map(int,row.split()[-2:])
    totals=None
    if exe=='fast.exe':
        line,=re.findall(r'^PATHS (.+)$',text,re.M)
        totals=paths([int(s,16) for s in line.split()])
    return cpu,1000*ticks/(N*hz),totals

def web(label,mode):
    r=browser(mode,label,False,N)
    totals=None
    if mode=='fast':
        line,=[s for s in r['output'] if s.startswith('PATHS ')]
        totals=paths(list(map(int,line.split()[1:])))
    active,interval=zip(*r['samples'],strict=True)
    assert len(active)==N and all(0<a<=t for a,t in r['samples'])
    print(label,'mean active %.5f active p95 %.5f mean interval %.5f interval p95 %.5f max %.5f'%
          (fmean(active),pct95(active),fmean(interval),pct95(interval),max(interval)),flush=True)
    return fmean(active),pct95(interval),totals

if __name__=='__main__':
    for name in ('blind/lights.exe','fast.exe','web/fast.wasm','web/direct.wasm'):
        print(name,sha256((d/name).read_bytes()).hexdigest())
    for k in range(1,4):
        label='speed%d-'%k
        cpu,wall,_=windows(label+'original','blind/lights.exe')
        nc,nw,npaths=windows(label+'native','fast.exe')
        direct,dp,_=web(label+'direct','direct')
        active,p95,wpaths=web(label+'fast','fast')
        assert wpaths==npaths
        print('trial',k,'native CPU/CPU %.5fx native wall/wall %.5fx fast Wasm active/original wall %.5fx active/original CPU %.5fx active/direct %.5fx'%
            (nc/cpu,nw/wall,active/wall,active/cpu,active/direct),flush=True)
        if max(nw/wall,active/wall)>5 or p95>33.3:
            raise SystemExit('FAIL trial %d'%k)
    print('PASS')
