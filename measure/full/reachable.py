"""PE32 mixed sections. Only route decoded instructions. Unknown PCs remain holes."""
from collections import deque
from iced_x86 import Decoder,FlowControl as F,Mnemonic as M,OpKind as K

def follow(data, base, roots, pointers):
    end = base + len(data)
    decoder = Decoder(32,data,ip=base)
    code = {}
    used = bytearray(len(data))
    todo = deque(roots)
    hints = set(pointers)
    def visit(added,refs):
        while todo:
            pc = todo.popleft()
            while pc not in code:
                if not base <= pc < end:
                    raise ValueError(f"direct control outside code at {pc:#x}")
                q = pc-base
                decoder.position = q
                decoder.ip = pc
                i = decoder.decode()
                if i.is_invalid or any(used[q:q+i.len]):
                    raise ValueError(f"invalid or overlapping instruction at {pc:#x}")
                used[q:q+i.len] = b'\1'*i.len
                added.append(pc)
                code[pc] = i
                f = i.flow_control
                if f in (F.CALL,F.CONDITIONAL_BRANCH,F.UNCONDITIONAL_BRANCH):
                    todo.append(i.near_branch_target)
                if i.mnemonic in (M.PUSH,M.MOV) and i.op_count and i.op_kind(i.op_count-1)==K.IMMEDIATE32:
                    if base <= i.immediate32 < end:
                        refs.add(i.immediate32)
                if f not in (F.NEXT,F.CALL,F.INDIRECT_CALL,F.CONDITIONAL_BRANCH):
                    break
                pc = i.next_ip
    visit([],hints)
    # Relocated pointers can also be jump-table case labels. A reachable
    # destination is sufficient to route it but does not imply a new function.
    processed=set()
    while hints-processed:
        batch = hints-processed
        processed.update(batch)
        for pc in sorted(batch):
            if pc in code or used[pc-base]:
                continue
            decoder.position=pc-base
            decoder.ip=pc
            if decoder.decode().is_invalid:
                continue
            todo.append(pc)
            added, refs = [], set()
            try:
                visit(added,refs)
            except ValueError:
                # A speculative pointer to a literal must never override
                # the mandatory graph. Leave that entire path unroutable.
                todo.clear()
                for address in added:
                    i=code.pop(address)
                    used[address-base:i.next_ip-base]=bytes(i.len)
                continue
            hints.update(refs)
    return dict(sorted(code.items()))

def data_targets(pe, base, size):
    # Use only HIGHLOW references in non-executable sections as indirect
    # target hints. A code operand could point at a literal pool in .text.
    targets=set()
    for block in getattr(pe,'DIRECTORY_ENTRY_BASERELOC',[]):
        for r in block.entries:
            if r.type!=3:continue
            s=pe.get_section_by_rva(r.rva)
            if s.Characteristics & 0x20000000:continue
            target=pe.get_dword_at_rva(r.rva)
            if target is not None and base<=target<base+size:
                targets.add(target)
    return targets
