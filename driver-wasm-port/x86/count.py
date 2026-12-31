"""Instrument only the secondary benchmark image, never the playable image."""
from tune import L, out, wat2wasm, bodies, code, uleb

# One counter per table entry in unused space after the VA lookup table.
base=L.LIMIT+4*(L.hi-L.lo)
slots=1+sum(p.stat().st_size//4 for p in (out/'cold.bin',L.OUT/'dispatch.bin'))
if base+4*slots>L.PAGEMAP-(1<<20):raise ValueError('Insufficient scratch space')
src=L.preamble([])
src.append('(global $budget (mut i32) (i32.const 0))')
run=L.dispatcher()
target='local.get $slot call_indirect'
assert run.count(target)==1
# Keep both versions in one temporary module so the original function's
# body, global numbers, and type signatures can be compared before assembly.
src.append(run)
src.append(run.replace('$run (export "run")','$counted').replace(target,f"""
    local.get $slot i32.const 2 i32.shl
    local.get $slot i32.const 2 i32.shl i32.load offset={base}
    i32.const 1 i32.add i32.store offset={base}
    {target}"""))
orig,counted=list(bodies(bytes(wat2wasm('\n'.join(src)+')'))))[-2:]
data=(out/'tuned.wasm').read_bytes()
start,p,end=code(data)
last=end-len(orig)-len(uleb(len(orig)))
if data[last:end]!=uleb(len(orig))+orig:raise ValueError('Dispatcher mismatch')
body=uleb(len(counted))+counted
with (out/'counted.wasm').open('wb') as f:
    f.write(data[:start+1]);f.write(uleb(last-p+len(body)))
    f.write(data[p:last]);f.write(body);f.write(data[end:])
print('Counted dispatcher',slots,'slots at',hex(base))
