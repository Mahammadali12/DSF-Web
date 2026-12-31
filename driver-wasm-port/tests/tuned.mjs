// Compare fresh PE state, stack, SIMD output, integer flags and traps.
import {readFileSync as read} from 'node:fs';
import {bind,regs} from '../runtime/core.mjs';
import assert from 'node:assert/strict';

const layout=JSON.parse(read('build/layout.json'));
const targets=new Uint32Array(Uint8Array.from(read('build/dispatch.bin')).buffer);
const pes=['driver',process.env.DSF_COUNTED?'x86/counted':'x86/tuned'].map(name=>{
    const cpu=bind(new WebAssembly.Module(read('build/'+name+'.wasm')),layout,targets);
    cpu.mapPE(read('../Driver.exe'));
    cpu.protect(0x200000,0x10000,3);
    cpu.protect(0x21c000,0x1000,3);
    cpu.word.fill(0x204000,0x21c000/4,0x21d000/4);
    return cpu;
});
const addresses=Object.keys(JSON.parse(read('build/x86/tuned.json'))).map(Number);
const names=[...regs,'ip','fault','bad','steps','cw','depth'];
function run({word,e,byte},pc,sp,base=0x204000){
    word.fill(0x204000,0x200000/4,0x210000/4);
    for(const reg of names)e[reg].value=0;
    byte.fill(0x45,1024,1152);
    e.loadXmm();
    for(const reg of regs)e[reg].value=base;
    e.flags.value=514;e.esp.value=sp;
    let next;
    try{next=e.run(pc,1)}catch(err){next=err.message}
    e.saveXmm();
    return [next,...names.map(k=>e[k].value),byte.slice(1024,1152),byte.slice(0x200000,0x210000)];
}
let comparisons=0;
for(const pc of addresses){
    for(const sp of [0x208800,0x208ff8,0x200000,0x20fff8,0x210000]){
        const [ref,opt]=pes.map(cpu=>run(cpu,pc,sp));
        assert.deepEqual(opt,ref,'different results at '+pc.toString(16)+' stack '+sp.toString(16));
        comparisons++;
    }
    // Aliased data registers crossing mapped, read-only or absent pages.
    for(const [base,permission] of [[0x204ffc,3],[0x204ffc,1],[0x204ffc,0],[0x20fffc,3],[0x200002,3],[0x208800,3]]){
        const [ref,opt]=pes.map(cpu=>{
            cpu.protect(0x205000,4096,permission);
            try{return run(cpu,pc,0x208800,base)}
            finally{cpu.protect(0x205000,4096,3)}
        });
        assert.deepEqual(opt,ref,'different results at '+pc.toString(16)+' data '+base.toString(16));
        comparisons++;
    }
}
for(const off of [0,4,-32,-16,0x600,0x7ff8]){
    const snapshots=pes.map(({word,e,byte})=>{
        const sp=0x208800;
        word.fill(0x34563456,0x200000/4,0x210000/4);
        word.set([0x148,sp+off,0x203000,0x204000,0x205000],sp/4);
        word.set([0,0xffffffff,0x55555555,0x7f008814],0x203000/4);
        word.set([0x134,0x490,0xabc,0x13579246],0x204000/4);
        word.set([0xffffffff,1,0xffffffff,0x87530857],0x205000/4);
        for(const reg of regs)e[reg].value=1121+regs.indexOf(reg);
        e.esp.value=sp;
        let next;
        try{next=e.run(0x4085d0,1)}catch(err){next=err.message}
        return [next,...names.map(k=>e[k].value),byte.slice(0x200000,0x210000)];
    });
    assert.deepEqual(snapshots[0],snapshots[1],'SIMD select offset '+off);
}
console.log('SIMD selection and alias checks passed');
console.log(comparisons,'block and fault comparisons passed');
// The four-record shader loop must yield exactly on fuel exhaustion,
// including when its second iteration advances into an unmapped page.
function shaderLoop({word,e,byte},fuel,source,sp){
    const pc=0xbc6ff0;
    byte.fill(0,0x200000,0x210000);
    for(let i=0;i<256;i++)word[(0x206000>>>2)+i]=0x12340000+i;
    for(const k of names)e[k].value=0;
    e.flags.value=514;
    e.esp.value=sp;
    word[(sp+32)>>>2]=9;
    e.eax.value=source;
    e.ecx.value=0x21c000-0x1824c;
    e.edx.value=0x202010;
    e.ebx.value=0x202008;
    e.edi.value=0x203010;
    let next;
    try{next=e.run(pc,fuel)}catch(err){next=err.message}
    return [next,...names.map(k=>e[k].value),byte.slice(0x200000,0x210000)];
}
for(const fuel of [1,2,3,8,9])for(const source of [0x206020,0x20ffe0]){
    const [ref,fast]=pes.map(cpu=>shaderLoop(cpu,fuel,source,0x208800));
    assert.deepEqual(fast,ref);
    if(fuel>1&&source===0x20ffe0){
        assert.equal(pes[1].e.steps.value,1);
        assert.equal(pes[1].e.fault.value,1);
    }else{
        assert.equal(pes[1].e.steps.value,fuel);
        assert.equal(fast[0],fuel===9?0xbc71c5:0xbc6ff0);
    }
}
console.log('10 shader loop budget and fault cases passed');
if(process.env.DSF_COUNTED){
    const cpu=pes[1];
    const slot=targets.indexOf(0xbc6ff0)+1;
    assert(slot>0);
    const counter=layout.limit/4+layout.hi-layout.lo+slot;
    const before=cpu.word[counter];
    shaderLoop(cpu,9,0x206020,0x208800);
    assert.equal(cpu.word[counter]-before,1);
    console.log('9 shader iterations used one dispatch');
}
for(const pc of [0x408f70,0xb9c290,0xb9d270,0xbc6ff0]){
    if(!addresses.includes(pc))continue;
    const runs=[[],[]];
    for(let j=0;j<14;j++){
        const k=(j^(j>>1))&1,cpu=pes[k],{e}=cpu;
        run(cpu,pc,0x208800);
        const t=performance.now();
        for(let i=0;i<30000;i++){
            e.esp.value=0x208800;e.ecx.value=0x204000;
            e.ebx.value=0x204000;e.edx.value=0x204000;
            e.eax.value=0x204000;e.edi.value=0x204000;
            e.run(pc,1);
        }
        runs[k].push(performance.now()-t);
    }
    console.log(pc.toString(16),runs.map(xs=>xs.sort((a,b)=>a-b)[3].toFixed(2)),'ms');
}
