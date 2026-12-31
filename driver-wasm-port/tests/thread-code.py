"""Summarize the original instructions behind the guest worker samples."""
from collections import Counter,defaultdict
import csv, hashlib
from pathlib import Path
import pefile
from iced_x86 import Decoder,FlowControl,Mnemonic,OpKind

data=Path('Driver.exe').read_bytes()
inventory=Path('.bench/4a')
assert hashlib.sha256(data).hexdigest() in (inventory/'scan.log').read_text()
pe=pefile.PE(data=data,fast_load=True)
image=pe.get_memory_mapped_image()
base=pe.OPTIONAL_HEADER.ImageBase
funcs={0x91ab20,0x918960,0x8b3340,0x91c8d0,0x4085d0,0x40b110,0x40b1c0,0xbc8530}
names={v:k.lower() for k,v in vars(Mnemonic).items() if isinstance(v,int)}
ops=defaultdict(Counter)
calls=defaultdict(Counter)
inbound=defaultdict(Counter)
with (inventory/'blocks.tsv').open() as f:
    for row in csv.DictReader(f,delimiter='\t'):
        for owner in row['owners'].split(','):
            if not owner or int(owner,16) not in funcs:continue
            ip,end=[int(row[k],16) for k in ('start','endExclusive')]
            fn=int(owner,16)
            for ins in Decoder(32,image[ip-base:end-base],ip=ip):
                ops[fn][names[ins.mnemonic]]+=1
                if ins.flow_control==FlowControl.CALL:
                    calls[fn][f'{ins.near_branch_target:08x}']+=1
with (inventory/'edges.tsv').open() as f:
    for row in csv.DictReader(f,delimiter='\t'):
        if row['kind']=='call' and int(row['target'],16) in funcs:
            inbound[int(row['target'],16)][row['site']]+=1
for addr in sorted(funcs):
    print(f'{addr:08x}',ops[addr].total(),'instructions', 'incoming calls',inbound[addr].total())
    print('math',[(op,n) for op,n in ops[addr].most_common() if op.startswith('f') or op.endswith(('ps','ss','pd','sd'))][:18])
    print('direct calls',calls[addr].most_common(10))
