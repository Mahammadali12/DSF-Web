"""Compile PE startup regions to C and install their Wasm exports into the AOT table."""
import hashlib
import json
import struct
import sys
from collections import deque
from pathlib import Path

import lift
import pefile

out=Path(sys.argv[1])
layout=json.loads(Path('build/layout.json').read_text())
exe=Path('../Driver.exe').read_bytes()
if hashlib.sha256(exe).hexdigest()!=layout['hash']:
    raise ValueError('translation belongs to another image')
image=pefile.PE(data=exe,fast_load=True)
base=image.OPTIONAL_HEADER.ImageBase
entry=base+image.OPTIONAL_HEADER.AddressOfEntryPoint
section=image.get_section_by_rva(entry-base)
lo=base+section.VirtualAddress
text=section.get_data()[:section.Misc_VirtualSize]
assert (entry,lo,base)==(layout['entry'],layout['lo'],layout['base'])
slots={pc:i for i,(pc,) in enumerate(struct.iter_unpack('<I',Path('build/dispatch.bin').read_bytes()),1)}
lifter=lift.RawLifter(text,lo,comments=False)
lifter.cur_fmask=lift.F_ALL
# Only substitute complete integer blocks. All other blocks retain their
# original offline translation, including x87, MMX, SIMD and locked operations.
integer=set('mov movzx movsx lea push pop xor add sub or and inc dec cmp test neg not leave nop'.split())
def lower(pc):
    code=[]
    for ins in lifter.md.disasm(text[pc-lo:pc-lo+256],pc):
        op=ins.mnemonic
        after=ins.address+ins.size
        if op in ('jmp','call'):
            target=lifter.rd(ins.operands[0])
            code.append(f'uint32_t dest={target};')
            if op=='call':
                code.append(f'PUSH32({after}u);')
            code.append('return dest;')
            edges=[after] if op=='call' else []
            if ins.operands[0].type==lift.X86_OP_IMM:
                edges.append(ins.operands[0].imm & 0xffffffff)
            return code,edges
        if op.startswith('j') and op[1:] in lift.CC:
            target=ins.operands[0].imm & 0xffffffff
            code.append(f'return {lift.CC[op[1:]]}?{target}u:{after}u;')
            return code,[target,after]
        if op=='ret':
            n=ins.operands[0].imm if ins.operands else 0
            code.append(f'uint32_t dest;POP32(dest);c->esp+={n}u;return dest;')
            return code,[]
        if op not in integer or 0x66 in ins.prefix and op in ('push','pop'):
            raise lift.Unsupported(op)
        code.extend(lifter.insn(ins,set()))
        if after in slots:
            code.append(f'return {after}u;')
            return code,[after]
    raise lift.Unsupported('too long')

todo=deque([entry])
seen=set()
regions={}
while todo and len(regions)<1200:
    pc=todo.popleft()
    if pc in seen or pc not in slots:continue
    seen.add(pc)
    try:
        body,edges=lower(pc)
    except lift.Unsupported:
        continue
    regions[pc]=body
    todo.extend(edges)
assert entry in regions
# Wasm-only adapters avoid JS transitions when C code returns to another
# static translation. Scratch space is outside guest pages and table indices.
scratch=1124401152
assert layout['pageMap']+layout['limit']//4096<=scratch
names='eax ecx edx ebx esp ebp esi edi flags fs'.split()
wat=['(module','(import "cpu" "memory" (memory 17168 17168 shared))',
     '(import "cpu" "blocks" (table 1 funcref))']
for name in names:wat.append(f'(import "cpu" "{name}" (global ${name} (mut i32)))')
c=['#include "runtime.h"',
   'typedef struct { uint32_t r[8], flags, fs; } State;',
   '_Static_assert(sizeof(State)==40,"unexpected layout");']
for pc,body in regions.items():
    wat.append(f'(import "c" "r{pc:x}" (func $r{pc:x} (param i32)(result i32)))')
    c.extend([f'static inline uint32_t body{pc:x}(CPU *c){{',*body,'}',
        f'__attribute__((export_name("r{pc:x}"))) uint32_t r{pc:x}(State *s){{',
        'CPU regs; CPU *c=&regs; __builtin_memcpy(c->r,s->r,32);',
        'c->fs_base=s->fs; c->gs_base=0; eflags_set(c,s->flags);',
        f'uint32_t next=body{pc:x}(c);',
        '__builtin_memcpy(s->r,c->r,32);',
        's->flags=(s->flags&~0x8d5u)|(eflags_get(c)&0x8d5u); return next;}'])
shader,upload,clear=0xbc6ef0,0xbc6ff0,0x40a480
assert clear not in regions and clear in slots
assert upload not in regions and upload in slots
assert shader not in regions and shader in slots
wat.append(Path('x86/shader.wat').read_text().replace('@RESULT@',str(scratch+64)).replace('@SLOT@',str(slots[shader])).replace('@UPLOAD@',str(slots[upload])).replace('@CLEAR@',str(slots[clear])))
wat+=['(global $calls (export "calls") (mut i32) (i32.const 0))',
      '(global $entered (export "entered") (mut i32) (i32.const 0))']
for pc in regions:
    wat.append(f'(func $b{pc:x} (result i32)')
    for j,name in enumerate(names):
        wat.append(f'i32.const {scratch+4*j} global.get ${name} i32.store')
    wat.append(f'i32.const {scratch} call $r{pc:x}')
    for j,name in enumerate(names[:-1]):
        wat.append(f'i32.const {scratch+4*j} i32.load global.set ${name}')
    if pc==entry:wat.append(f'i32.const {entry} global.set $entered')
    wat.append('global.get $calls i32.const 1 i32.add global.set $calls)')
    wat.append(f'(elem (i32.const {slots[pc]}) $b{pc:x})')
wat.append(')')
(out/'link.wat').write_text('\n'.join(wat))
(out/'regions.c').write_text('\n'.join(c))
info=dict(sha256=layout['hash'],entry=entry,textBytes=len(text),staticBlocks=len(slots),shaderSlot=slots[shader],uploadSlot=slots[upload],clearSlot=slots[clear],
          cBlocks=len(regions),slots={hex(pc):slots[pc] for pc in regions})
(out/'regions.json').write_text(json.dumps(info))
print({k:v for k,v in info.items() if k!='slots'})
