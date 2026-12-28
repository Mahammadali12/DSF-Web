"""Audit the original safety rule, with post-hoc names from the frozen score."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'full'))
import fast,pefile
from iced_x86 import Decoder
from collections import Counter
# Two separate leaves. A balanced load/store pair and an integer load.
good=bytes.fromhex('d9 44 24 04 d9 1c 24 c3')
other=bytes.fromhex('db 04 24 db 1c 24 c3')
assert fast.safe_image(good)
# FILD and FISTP are allowed, FIADD isn't.
assert fast.safe_image(other)
bad=other[:3]+bytes.fromhex('da 04 24')+other[3:]
assert not fast.safe_image(good+bad)
print('isolated leaf',good.hex(),True,'with FIADD sibling',bad.hex(),False)
d=Path('.bench/lights2')
pe=pefile.PE(str(d/'blind/lights.exe'))
sec=pe.sections[0]
data=sec.get_data()[:sec.Misc_VirtualSize]
assert not fast.safe_image(data)
roots={int(x.split()[0],16):x.split()[1] for x in (d/'score.txt').read_text().splitlines()[2:]}
counts=Counter()
for i in Decoder(32,data,ip=pe.OPTIONAL_HEADER.ImageBase+sec.VirtualAddress):
    k=i.ip-pe.OPTIONAL_HEADER.ImageBase-sec.VirtualAddress
    raw=data[k:k+i.len]
    if fast.safe_image(raw):continue
    name=fast.names[i.mnemonic]
    assert name.startswith('F') and name not in fast.allowed
    print('%08x'%i.ip,roots[max(r for r in roots if r<=i.ip)],raw.hex(),str(i),'F outside allowed')
    counts[name]+=1
print('rejecting instructions',sum(counts.values()),dict(counts))
