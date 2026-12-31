import {readFileSync as read} from 'node:fs';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {bind,regs} from '../runtime/core.mjs';
const sha = b=>createHash('sha256').update(b).digest('hex');
const layout=JSON.parse(read('build/layout.json'));
const file=read('../Driver.exe');
assert.equal(sha(file),layout.hash);
const image=process.env.DSF_COUNTED?'x86/counted':process.env.DSF_TUNED||process.env.DSF_LINKED?'x86/tuned':'driver';
const targets=new Uint32Array(Uint8Array.from(read('build/dispatch.bin')).buffer);
const {e,byte,protect,mapPE} = bind(new WebAssembly.Module(read('build/'+image+'.wasm')),layout,targets);
let run=e.run,hooks;
if(process.env.DSF_LINKED){
    const manifest=JSON.parse(read('build/x86/shader.json'));
    assert.equal(targets[manifest.shaderSlot-1],0xbc6ef0);
    const mod=name=>new WebAssembly.Module(read('build/x86/'+name+'.wasm'));
    const c=new WebAssembly.Instance(mod('shader'),{env:{memory:e.memory}}).exports;
    assert.equal(targets[manifest.uploadSlot-1],0xbc6ff0);
    assert.equal(targets[manifest.clearSlot-1],0x40a480);
    const original={clear:e.blocks.get(manifest.clearSlot),shader:e.blocks.get(manifest.shaderSlot),upload:e.blocks.get(manifest.uploadSlot)};
    hooks=new WebAssembly.Instance(mod('shader-link'),{cpu:e,c,original}).exports;
    run=hooks.run;
}
mapPE(file);
protect(0x200000,0x100000,3);
const cases=JSON.parse(read('build/cases.json'));
let passed=0;
// Check exact single-step flow first, then allow direct branches within a
// slice. A mid-function oracle stop must still use one-block stepping.
for(const budget of [1,17,10000])for(const t of cases) {
    if(budget!==1 && t.fn===0x5b7dbf)continue;
    const mem=byte.subarray(0x200000,0x300000);
    mem.fill(0);
    for(const [a,h] of t.init)mem.set(Buffer.from(h,'hex'),a);
    regs.forEach((r,i)=>e[r].value=t.args[i]);
    for(let i=0;i<8;i++)byte.fill(i+1,1024+16*i,1040+16*i);
    e.loadXmm();
    let ip=t.fn;
    const trace=[];
    try {
        for(let i=0;i<100000 && (t.fault.length || ip!==t.stop);i++){
            trace.push(ip);
            ip=run(ip,budget)>>>0;
            assert(e.steps.value<=budget);
            if(e.fault.value||!e.steps.value)throw Error('No translation at '+ip.toString(16));
        }
    } catch(err) {
        if(!t.fault.length || !(err instanceof WebAssembly.RuntimeError))throw err;
        ip=e.ip.value>>>0;
        assert.equal(e.bad.value>>>0,t.fault[0]);
        assert.equal(e.fault.value,1);
    }
    assert.equal(ip,t.stop,t.key);
    // Unicorn may split REP into individual iterations. Check all lifted
    // block entries in order, allowing additional reference boundaries.
    let j=0;
    for(const a of t.trail)if(trace[j]===a)j++;
    assert.equal(j,trace.length,t.key+' control flow');
    e.saveXmm();
    regs.forEach((r,i)=>assert.equal(e[r].value>>>0,t.registers[i],t.key+' '+r));
    t.xmm.forEach((x,i)=>assert.equal(Buffer.from(byte.subarray(1024+i*16,1040+i*16)).toString('hex'),x,t.key+' xmm'+i));
    assert.equal(sha(mem),t.hash,t.key+' memory');
    assert.equal(e.depth.value,0,t.key+' x87 balance');
    passed++;
}
if(hooks){
    assert(hooks.lookupBlocks.value>0);
    console.log(hooks.lookupBlocks.value,'shader lookup blocks retired by C');
}
if(process.env.DSF_COUNTED){
    const counts=new Uint32Array(byte.buffer,layout.limit+4*(layout.hi-layout.lo),e.blocks.length);
    assert.equal(counts[0],0);
    assert(counts.some(n=>n>0));
}
console.log(image,passed,'cases matched registers, EFLAGS, SIMD, control flow, full writable memory and fault sites');
