"""Specialize exact guest page-check sequences while retaining fault exits."""
import re
from wasmtime import wat2wasm

def access_checks(lift, bodies):
    # Generate probes with the same local numbering as leaf functions and
    # fused regions. Only the address calculation and the precise trap path
    # vary per instruction. Leave both untouched in the output.
    table=lift.PAGEMAP-(1<<20)
    marker='(i32.const 0)'
    probes=['(module']
    keys=[]
    for param in ('','(param i32)'):
        for width in (8,16,32,64,128):
            for mode in (1,2):
                before=lift.check(type('Site',(),{'ip':0}),marker,width,mode==2)
                before=before.split('@@FLUSH@@')[0]
                page=f'(i32.load8_u offset={table} (i32.shr_u (local.get $m) (i32.const 12)))'
                if width==8:
                    after=f'''(block (result i32) (local.set $m {marker})
                        (if (i32.eqz (i32.and {page} (i32.const {mode}))) (then '''
                else:
                    # The outer block returns the validated address. A pair
                    # hit branches straight there. On a miss the access is
                    # valid exactly when the starting page permits it and
                    # the entire operand is within that page.
                    after=f'''(block (result i32) (local.set $m {marker})
                        (br_if 0 (local.get $m)
                            (i32.and (local.tee $page {page}) (i32.const {mode*4}))) drop
                        (if (i32.or
                            (i32.eqz (i32.and (local.get $page) (i32.const {mode})))
                            (i32.gt_u (i32.and (local.get $m) (i32.const 4095))
                                      (i32.const {4096-width//8}))) (then '''
                for body in (before,after):
                    probes.append(f'(func {param} (result i32) {lift.LOCALS} {body} unreachable)) (local.get $m)))')
                keys.append((width,mode))
    probe=bytes(wat2wasm('\n'.join(probes)+')'))
    def extract(body):
        # The template starts at local.set $m and ends after if (void).
        start=body.index(bytes.fromhex('027f4100'))+4
        end=body.index(bytes.fromhex('0440000b'),start)+2
        return body[start:end]
    parts=[extract(body) for body in bodies(probe)]
    replacements=dict(zip(parts[::2],parts[1::2]))
    if len(replacements)!=len(keys):raise ValueError('Ambiguous access check')
    # Search for the complete emitted instruction sequence, never an
    # individual opcode, operand or address. No runtime Wasm rewriting.
    pattern=re.compile(b'|'.join(map(re.escape,replacements)))
    return lambda body:pattern.subn(lambda m:replacements[m[0]],body)
