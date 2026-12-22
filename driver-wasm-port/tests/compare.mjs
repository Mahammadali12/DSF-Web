// Compare the unmodified PE routine at its original VA on both paths.
// The guest harness re-enters with ECX=this and the same stack address.
// Does not measure rendering, scheduling or a game frame.
import { readFileSync as read, writeFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import assert from 'node:assert/strict';
import { V86 } from '../../driver-sf-web/bottleship/vendor/v86/build/libv86.mjs';
import { createX87Workload } from '../../driver-sf-web/bottleship/tools/bench-v86/x87-workload.mjs';
import { SHIPPING_JIT } from '../../driver-sf-web/bottleship/tools/jit-config/shipping.mjs';
import { bind,regs } from '../runtime/core.mjs';
const sha = b=>createHash('sha256').update(b).digest('hex');
const layout=JSON.parse(read('build/layout.json'));
const exe=read('../Driver.exe');
assert.equal(sha(exe),layout.hash);
const a=bind(new WebAssembly.Module(read('build/driver.wasm')),layout,new Uint32Array(Uint8Array.from(read('build/dispatch.bin')).buffer));
a.mapPE(exe);
a.protect(0x200000,0x100000,3);
const wasm='../driver-sf-web/bottleship/vendor/v86/build/v86.wasm';
const harness=createX87Workload(V86,{wasm,shipping:SHIPPING_JIT});
const {em,c,w}=await harness.boot(harness.image('flags-sse-reg'));
const fn=0xbc72d0, stop=0x310000, test=JSON.parse(read('build/cases.json')).find(x=>x.key==='bc72d0-127-128-0-0');
c.mem8.set(a.byte.subarray(0xbc6000,0xbc8000),0xbc6000);
for(const m of [c.mem8,a.byte]){
    m.fill(0,0x200000,0x300000);
    for(const [p,h] of test.init)m.set(Buffer.from(h,'hex'),p+0x200000);
}
const le=n=>[n&255,n>>>8&255,n>>>16&255,n>>>24&255];
// dec [0x300000], jz halt, mov esp,stack, mov ecx,obj, jmp fn, hlt
c.mem8.set([0xff,0x0d,...le(0x300000),0x74,15,0xbc,...le(test.args[4]),0xb9,...le(test.args[1]),0xe9,...le(fn-stop-23),0xf4],stop);
function old(n) {
    c.reg32.set(test.args.slice(0,8));
    c.instruction_pointer[0]=fn;c.in_hlt[0]=0;c.write32(0x300000,n);
    const compiled=globalThis.__jitCompileStats.count;
    const count=c.instruction_counter[0];
    const slots=[...new Set(globalThis.__wasmDump.out.map(x=>x.table_index))];
    const hits=()=>slots.reduce((s,i)=>s+w.jit_get_module_entry_total(i),0);
    const before=hits(), t=performance.now();
    let k=0;
    while(!c.in_hlt[0] && ++k<100000)c.main_loop();
    const ms=performance.now()-t;
    assert.ok(c.in_hlt[0]);assert.equal(c.read32s(0x300000),0);
    assert.equal(sha(c.mem8.subarray(0x200000,0x300000)),test.hash);
    return {ms,hits:hits()-before,retired:(c.instruction_counter[0]-count)>>>0,newModules:globalThis.__jitCompileStats.count-compiled};
}
function fresh(n){
    const {e}=a;
    regs.forEach((r,i)=>e[r].value=test.args[i]);
    const t=performance.now();
    let pc;
    for(let i=0;i<n;i++){
        e.ecx.value=test.args[1];e.esp.value=test.args[4];pc=e.run(fn,10000);
    }
    const ms=performance.now()-t;
    assert.equal(pc,stop);
    assert.equal(sha(a.byte.subarray(0x200000,0x300000)),test.hash);
    return ms;
}
try {
    for(let i=0;i<4;i++){old(350);fresh(350);await new Promise(r=>setTimeout(r,10));}
    const runs=[],n=2000;
    for(let i=0;i<7;i++){
        let v86,translated;
        if(i%2){translated=fresh(n);v86=old(n);}else{v86=old(n);translated=fresh(n);}
        assert.ok(v86.hits>0);assert.equal(v86.newModules,0);
        runs.push({v86,translated});
    }
    const med=a=>a.sort((x,y)=>x-y)[3];
    const summary={fn,n,node:process.version,v86Hash:sha(read(wasm)),v86ms:med(runs.map(r=>r.v86.ms)),wasmMs:med(runs.map(r=>r.translated))};
    summary.speedup=summary.v86ms/summary.wasmMs;
    console.log(summary);
    writeFileSync('build/compare.json',JSON.stringify({summary,runs},null,2));
} finally {em.destroy()}
