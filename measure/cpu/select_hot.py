from read import *
import lift
lift.split_operand=lambda val,*args,**kwargs:f'0x{val&0xffffffff:x}u'
L=lift.Lifter('Driver.exe')
hits=collections.Counter()
for a in samples.values():hits.update(a)
calls=collections.defaultdict(list)
for m in re.finditer(b'\xe8',L.TDATA[:-4]):
    ip=L.TVA+m.start()
    t=ip+5+struct.unpack_from('<i',L.TDATA,m.start()+1)[0]
    if L.in_text(t):calls[t].append(ip)
def body(entry):
    blocks,_=L.discover(entry)
    return dict(sorted({i.address:i for bb in blocks.values() for i in bb}.items()))
def dump(a):
    for i in body(a).values():print(f'{i.address:08x}',i.mnemonic,i.op_str)
def rank():
    found=[]
    for a in calls:
        if a%16:continue
        off=a-L.TVA
        if L.TDATA[off-1]!=204:continue
        end=L.TDATA.find(b'\xcc\xcc',off)
        if end<0 or end-off>2500:continue
        if not any(x in hits for x in range(a,end+L.TVA)):continue
        b=body(a)
        score=sum(hits[x] for x in b)
        if not score:continue
        nc=[i.op_str for i in b.values() if i.mnemonic=='call']
        fp=sum(i.mnemonic.startswith('f') for i in b.values())
        simd=sum('xmm' in i.op_str for i in b.values())
        found.append((score,a,len(b),fp,simd,len(nc),len(set(nc))))
    return sorted(found,reverse=True)
if __name__=='__main__':
    for score,a,*fields in rank():print(score,f'{a:08x}',*fields)
