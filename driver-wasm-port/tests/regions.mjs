// Exercise real loop bodies in the installed PE. No game bytes in fixtures.
import {readFileSync as read} from 'node:fs';
import {bind,regs} from '../runtime/core.mjs';
import assert from 'node:assert/strict';
const layout=JSON.parse(read('build/layout.json'));
const binary=read('../Driver.exe');
function load(dir){
    const m=new WebAssembly.Module(read(dir+'/driver.wasm'));
    const c=bind(m,layout,new Uint32Array(Uint8Array.from(read(dir+'/dispatch.bin')).buffer));
    c.mapPE(binary);
    c.protect(0x200000,0x100000,3);
    return c;
}
const fill=0x6bc800,scan=0xbc2221;
const obj=0x200000,meta=0x210000,dst=0x220000;
function init({word,e,byte},address=dst){
    for(const reg of regs)e[reg].value=reg==='flags'?514:0;
    e.esi.value=obj;
    e.ecx.value=0x73;
    e.edi.value=obj;
    word[(obj+0x17c)/4]=meta;
    word[(obj+0x180)/4]=address;
    word[(meta+0xa2a4)/4]=32768;
    byte.fill(0,dst,dst+32768);
}
const current=load('build'),{e,byte}=current;
// A real script call, its callee, then the formerly missing return address.
// Check exact fuel boundaries and the observable state on a fault in callee.
const sp=0x2f0000,ret=0x310000;
for(const fuel of [1,2,3,4]){
    init(current);
    e.esp.value=sp;e.eax.value=obj;
    const w=current.word;
    w[sp/4]=ret;w[sp/4+1]=obj;
    w[(obj+0x36c)/4]=meta;
    w[(meta+0x25f0)/4]=123;
    w[(obj+8)/4]=fuel===4?ret:dst;
    if(fuel===4){
        assert.throws(()=>e.run(0x67a1d3,fuel),WebAssembly.RuntimeError);
        assert.equal(e.ip.value,0x5e962d);
        assert.equal(e.steps.value,1);
        assert.equal(e.esp.value,sp-12);
        assert.equal(e.bad.value,ret);
        continue;
    }
    assert.equal(e.run(0x67a1d3,fuel),[0,0x5e9620,0x67a1f1,ret][fuel]);
    assert.equal(e.steps.value,fuel);
    if(fuel===1)assert.equal(w[(sp-12)/4],0x67a1f1);
    if(fuel>=2){
        assert.equal(new Float32Array(byte.buffer,dst,1)[0],123);
        assert.equal(w[dst/4+1],3);
        assert.equal(w[(obj+8)/4],dst+8);
    }
    if(fuel===3)assert.equal(e.esp.value,sp+4);
}
// Script math callbacks, including the floor call observed in Story.
for(const va of [0x5fba50,0x5fba80,0x5fb890,0x5fbe10]){
    assert(current.word[(layout.limit>>>2)+va-layout.lo]);
}
// Exercise every valid EBX through the original indexed jump. Each arm
// must itself have a compiled entry even if no previous trace used it.
for(let i=0;i<=12;i++){
    e.ebx.value=i;
    const arm=current.word[(0x439458>>>2)+i];
    assert.equal(e.run(0x4392f6,1),arm);
    assert(current.word[(layout.limit>>>2)+arm-layout.lo]);
}
for(const fuel of [1,2,3,17,127,999,32768]){
    init(current);
    assert.equal(e.run(fill,fuel),fuel===32768?0x6bc818:fill);
    assert.equal(e.steps.value,fuel);
    assert.equal(e.eax.value,fuel);
    assert(byte.subarray(dst,dst+fuel).every(x=>x===0x73));
    assert.equal(byte[dst+fuel],0);
}
for(let fuel=1;fuel<=68;fuel++){
    init(current);
    assert.equal(e.run(scan,fuel),fuel===68?0xbc27b5:fuel%2?0xbc27ab:scan);
    assert.equal(e.steps.value,fuel);
    assert.equal(e.ebp.value,fuel>>1);
}
for(const n of [0,1,7,39]){
    init(current,0x300000-n);
    assert.throws(()=>e.run(fill,n+1),WebAssembly.RuntimeError);
    assert.equal(e.fault.value,2);
    assert.equal(e.bad.value,0x300000);
    assert.equal(e.ip.value,0x6bc806);
    assert.equal(e.steps.value,n);
    assert.equal(e.eax.value,n);
    assert.equal(e.edx.value,0x300000-n);
}
console.log('79 loop and fault cases, 4 direct-call cases and switch and callback checks passed');
if(process.env.DSF_BASELINE){
    const variants=[load(process.env.DSF_BASELINE),current];
    for(const [entry,fuel,times] of [[fill,32768,80],[scan,68,40000]]){
        const samples=[[],[]];
        for(let i=0;i<18;i++){
            const j=(i>>1^i)&1,cpu=variants[j];
            init(cpu);
            const {e}=cpu;
            const start=performance.now();
            let stop;
            for(let k=0;k<times;k++){
                e.eax.value=0;e.ebp.value=0;
                stop=e.run(entry,fuel);
            }
            const elapsed=performance.now()-start;
            assert.equal(stop,entry===fill?0x6bc818:0xbc27b5);
            assert.equal(e.steps.value,fuel);
            if(i>=4)samples[j].push(elapsed);
        }
        const ms=samples.map(a=>a.sort((a,b)=>a-b)[3]);
        console.log(entry.toString(16),fuel*times,'blocks, previous vs current medians',ms,'ms, ratio',ms[0]/ms[1]);
    }
}
