"""Post-score audit only. No edits to the blind predictions or generator."""
from pathlib import Path
import re,json
from iced_x86 import Decoder,FlowControl as F,OpKind as K,Register as R
import pefile
d=Path('.bench/lights2')
score=(d/'score.txt').read_text()
names={int(pc,16):name for pc,name in re.findall(r'^(0x\w+) (\S+) ',score,re.M)}
roots=sorted(int(pc,16) for pc in json.loads((d/'predictions.json').read_text())['functions'])
pe=pefile.PE(str(d/'blind/lights.exe'))
imports={s.address:s.name.decode() for dll in pe.DIRECTORY_ENTRY_IMPORT for s in dll.imports}
sec,=[s for s in pe.sections if s.Characteristics&0x20000000]
code={i.ip:i for i in Decoder(32,sec.get_data()[:sec.Misc_VirtualSize],
                              ip=pe.OPTIONAL_HEADER.ImageBase+sec.VirtualAddress)}
branches=(F.UNCONDITIONAL_BRANCH,F.CONDITIONAL_BRANCH,F.CALL)
for addr in sorted(names.keys()-set(roots)):
    prev=max(p for p in roots if p<addr)
    after=min(p for p in roots if p>addr)
    print(f'{names[addr]} {addr:#010x} inside candidate {names[prev]} [{prev:#010x},{after:#010x})')
    for i in code.values():
        if i.flow_control in branches and i.near_branch_target==addr:
            owner=max(p for p in names if p<=i.ip)
            print(f'  from {names[owner]} {i.ip:#010x} {i}')
    for p,i in code.items():
        if addr<=p<after:
            dest=''
            if i.flow_control==F.CALL:dest=names.get(i.near_branch_target,'')
            if (i.flow_control in (F.INDIRECT_CALL,F.INDIRECT_BRANCH) and i.op0_kind==K.MEMORY
                and i.memory_base==i.memory_index==R.NONE):
                dest=imports.get(i.memory_displacement,'')
            print(f'  {p:#010x} {i} {dest}'.rstrip())
            if i.flow_control in (F.RETURN,F.INDIRECT_BRANCH,F.UNCONDITIONAL_BRANCH):break
