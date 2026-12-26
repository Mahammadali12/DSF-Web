"""Emit small WebAssembly regions with direct internal branches and local GPRs.

Each original VA keeps its own entry, including jump-table destinations. A region
never follows a dynamic edge. Fuel counts guest blocks, even on a back-edge.
"""
from collections import deque
from status import SAVES

LOCALS='(local $a i32)(local $b i32)(local $d i32)(local $v i32)(local $m i32)(local $page i32)(local $q i64)(local $wide i64)'+''.join(f'(local $r{i} i32)' for i in range(9))
CACHE='eax ecx edx ebx esp ebp esi edi flags'.split()
LOCALS+=SAVES
NO_CACHE=('(call $prefix)','(call $st ','(call $fpPush','(call $fpPop','(call $fpSet')


def regions(compiled,edges):
    # Co-locate nearby conditional targets, giving the fall-through path
    # preference. Limit code size so cold exits do not inflate tight loops.
    available={a for a,(s,n) in compiled.items() if n and len(s)<18000 and
               not any(x in s for x in NO_CACHE) and 'global.set $fault (i32.const 8)' not in s}
    for head in sorted(edges):
        if head not in available:continue
        group=set()
        q=deque([head])
        count=0
        while q and len(group)<12 and count<80:
            a=q.popleft()
            if a not in available or abs(a-head)>4096:continue
            group.add(a)
            available.remove(a)
            count+=compiled[a][1]
            if a in edges:q.extend(reversed(edges[a][1]))
        if len(group)>1 or head in edges[head][1]:
            yield sorted(group)


def localize(text):
    # Keep one shared exceptional exit for memory/alignment/division traps.
    loads=[];stores=[]
    for i,r in enumerate(CACHE):
        get=f'(global.get ${r})'
        put=f'(global.set ${r} '
        if get not in text and put not in text:continue
        loads.append(f'(local.set $r{i} {get})')
        if put in text:stores.append(f'{put}(local.get $r{i}))')
        text=text.replace(get,f'(local.get $r{i})').replace(put,f'(local.set $r{i} ')
    return ''.join(loads),text.replace('@@FLUSH@@',''),''.join(stores)


def chain(target,entries,steps='(global.get $steps)',stores=''):
    # A static exit can transfer control without revalidating a guest PC
    # through the central dispatch table. Charge only if fuel permits it.
    advance=f'(i32.add {steps} (i32.const 1))'
    return f'(if (i32.lt_u {advance} (global.get $budget)) (then {stores}(global.set $steps {advance})(return_call {entries[target]})))'


def emit_region(members,compiled,edges,entries,calls):
    name=f'$g{members[0]:x}'
    slots={a:i for i,a in enumerate(members)}
    wrappers=[];parts=[]
    for k,a in enumerate(members):
        invoke='return_call' if entries else 'call'
        wrappers.append(f'(func $b{a:x} (type $block) ({invoke} {name} (i32.const {k})))')
        text=compiled[a][0]
        def transfer(target):
            if target not in slots:
                jump=chain(target,entries,'(local.get $completed)','@@SAVE@@') if target in entries else ''
                return jump+f'(br $exit (i32.const {target}))'
            # The outer dispatcher counts the final block on normal return.
            guard=f'(br_if $exit (i32.const {target}) (i32.ge_u (i32.add (local.get $completed) (i32.const 1)) (global.get $budget))) drop'
            step='(local.set $completed (i32.add (local.get $completed) (i32.const 1)))'
            if target==a:jump=f'(br $again{k})'
            elif target>a:jump=f'(br $entry{slots[target]})'
            else:jump=f'(local.set $which (i32.const {slots[target]}))(br $dispatch)'
            return guard+step+jump
        if a in edges:
            tail,targets,condition=edges[a]
            assert text.endswith(tail)
            text=text[:-len(tail)]
            if len(targets)==2:
                text+=f'(if {condition} (then {transfer(targets[0])}))'+transfer(targets[1])
            else:text+=transfer(targets[0])
        else:
            if calls.get(a) in entries:
                text+=chain(calls[a],entries,'(local.get $completed)','@@SAVE@@')
            text+=' br $exit'
        # Only explicit guest traps contain unreachable. Retain the fault VA
        # and write back all partially advanced registers before rethrowing.
        text=text.replace('unreachable','(br $trap)')
        parts.append(f') (loop $again{k} {text}) unreachable')
    labels=' '.join(f'$entry{k}' for k in slots.values())
    nested=''.join(f'(block $entry{k} ' for k in reversed(range(len(members))))
    body=nested+f'(br_table {labels} $trap (local.get $which))'+''.join(parts)
    loads,body,stores=localize(body)
    body=body.replace('@@SAVE@@',stores)
    save=stores+'(global.set $steps (local.get $completed))'
    func=f'''(func {name} (param $which i32)(result i32) {LOCALS} (local $completed i32)
      (local.set $completed (global.get $steps)) {loads}
      (block $exit (result i32)
        (block $trap (loop $dispatch {body}) unreachable)
        {save} unreachable)
      {save})'''
    return func+''.join(wrappers)
