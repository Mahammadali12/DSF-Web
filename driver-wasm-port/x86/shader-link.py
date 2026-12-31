"""Bind the three existing shader/vector helpers to the translated block table."""
import hashlib
import json
from pathlib import Path
import struct
import wasmtime

out=Path('build/x86')
layout=json.loads(Path('build/layout.json').read_text())
if hashlib.sha256(Path('../Driver.exe').read_bytes()).hexdigest()!=layout['hash']:
    raise ValueError('Translation belongs to another image')
targets=Path('build/dispatch.bin').read_bytes()
slots={pc:i for i,(pc,) in enumerate(struct.iter_unpack('<I',targets),1)}
scratch=1124401216
assert layout['pageMap']+layout['limit']//4096<=scratch
info=dict(sha256=layout['hash'],staticBlocks=len(slots),shaderSlot=slots[0xbc6ef0],
          uploadSlot=slots[0xbc6ff0],clearSlot=slots[0x40a480])
link=['(module','(import "cpu" "memory" (memory 17168 17168 shared))',
      '(import "cpu" "blocks" (table 1 funcref))']
for name in 'eax ecx edx ebx esp ebp esi edi flags fs'.split():
    link.append(f'(import "cpu" "{name}" (global ${name} (mut i32)))')
body=Path('x86/shader.wat').read_text()
for key,val in [('RESULT',scratch),('SLOT',info['shaderSlot']),('UPLOAD',info['uploadSlot']),('CLEAR',info['clearSlot'])]:
    body=body.replace('@'+key+'@',str(val))
link.extend([body,')'])
(out/'shader-link.wasm').write_bytes(wasmtime.wat2wasm('\n'.join(link)))
(out/'shader.json').write_text(json.dumps(info))
print(info)
