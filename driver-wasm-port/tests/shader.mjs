import {readFileSync as read} from 'node:fs';
import assert from 'node:assert/strict';
import {bind,regs} from '../runtime/core.mjs';
const moduleFor=name=>new WebAssembly.Module(read('build/x86/'+name+'.wasm'));
const layout=JSON.parse(read('build/layout.json'));
const manifest=JSON.parse(read('build/x86/shader.json'));
const targets=new Uint32Array(Uint8Array.from(read('build/dispatch.bin')).buffer);
const compiled=moduleFor('tuned');
const lookup=0xbc6ef0;
assert.equal(targets[manifest.shaderSlot-1],lookup);
const start=0x200000,sp=start+0x100,bp=sp+32,desc=start+0x200,meta=start+0x300;
const vector=start+0x1000,src=start+0x2000,node=start+0x5000,table=start+0x6000;
const obj=table-0x1824c,end=start+0x10000;
const cpus=[false,true].map(link=>{
    const cpu=bind(compiled,layout,targets);
    cpu.mapPE(read('../Driver.exe'));
    cpu.protect(start,end-start,3);
    const {e}=cpu;
    if(!link)return {...cpu,run:e.run};
    const c=new WebAssembly.Instance(moduleFor('shader'),{env:{memory:e.memory}}).exports;
    assert.equal(targets[manifest.uploadSlot-1],0xbc6ff0);
    assert.equal(targets[manifest.clearSlot-1],0x40a480);
    const original={clear:e.blocks.get(manifest.clearSlot),shader:e.blocks.get(manifest.shaderSlot),upload:e.blocks.get(manifest.uploadSlot)};
    const hooks=new WebAssembly.Instance(moduleFor('shader-link'),{cpu:e,c,original}).exports;
    return {...cpu,run:hooks.run,hooks};
});
const names=[...regs,'steps','ip','bad','fault'];
function setup({e,byte,word},mode,count){
    byte.fill(0,start,end);
    for(let i=0;i<128;i++)byte[1024+i]=i;
    e.loadXmm();
    for(const name of names)e[name].value=0;
    word.set([0,0,0,count],(sp+16)/4);
    word.set([0x123,0x310000,desc],bp/4);
    word.set([0,count,vector,meta],desc/4);
    word[table/4]=src;
    for(let j=0;j<count;j++){
        const key=19+j;
        const rec=node+j*16;
        const hash=(obj+0x1d0d0+4*(key&255))/4;
        word.set([0xabc000+j,key],meta/4+j*2);
        word.set([j+7,j+8,j+9,j+10],vector/4+j*4);
        word.set([key,(j*2<<16)|((j*2+1)<<24),0],rec/4);
        if(mode!=='empty'&&(mode!=='mixed'||j%2))word[hash]=rec;
        if(mode==='collision'&&j%3===1)word[rec/4]=key+256;
        if(mode==='bad-node'&&j===2)word[hash]=end;
        if(mode==='bad-offset'&&j===3)word[rec/4+1]=0xffff;
        if(mode==='bad-source')word[desc/4+2]=end-32;
        if(mode==='bad-dest')word[table/4]=end-64;
        if(mode==='alias')word[table/4]=sp+16;
        if(mode==='alias-meta')word[table/4]=meta;
        if(mode==='unaligned')word[table/4]=src+1;
    }
}
function enter({e},count){
    e.esp.value=sp;e.ebp.value=bp;e.esi.value=0;e.edi.value=desc;
    e.ecx.value=obj;e.ebx.value=count;e.flags.value=0x2d7;
}
function snapshot(cpu,mode,count,fuel){
    setup(cpu,mode,count);
    enter(cpu,count);
    const {e,byte,run}=cpu;
    let pc;
    try{pc=run(lookup,fuel)}catch(err){pc=err.message}
    e.saveXmm();
    return [pc,...names.map(k=>e[k].value),byte.slice(1024,1152),byte.slice(start,end)];
}
let cases=0;
for(const mode of ['empty','mixed','full','collision','bad-node','bad-offset','bad-source','bad-dest','alias','alias-meta','unaligned']){
    for(let fuel=1;fuel<=40;fuel++){
        const [ref,actual]=cpus.map(cpu=>snapshot(cpu,mode,8,fuel));
        assert.deepEqual(actual,ref,mode+' with '+fuel+' blocks');
        cases++;
    }
}
assert(cpus[1].hooks.lookupBlocks.value>0);
console.log(cases,'C shader lookup comparisons passed');
for(const mode of ['empty','mixed','full']){
    const times=[[],[]],count=64;
    const loops=12000;
    for(const cpu of cpus)setup(cpu,mode,count);
    for(let j=0;j<14;j++){
        const k=(j^(j>>>1))&1;
        const cpu=cpus[k],{e,word,run}=cpu;
        let pc;
        const t=performance.now();
        for(let l=0;l<loops;l++){
            enter(cpu,count);
            word[(sp+16)/4]=word[(sp+24)/4]=0;
            pc=run(lookup,1024);
        }
        times[k].push(performance.now()-t);
        assert.equal(pc,0x310000);
        assert.equal(e.fault.value,0);
    }
    console.log(mode,'Wasm vs C, ms',times.map(row=>row.sort((a,b)=>a-b)[3].toFixed(2)));
}

const upload=0xbc6ff0;
function setupUpload(cpu,mode,count){
    setup(cpu,'empty',0);
    const {byte,word}=cpu;
    for(let j=0;j<count*4;j++){
        byte[meta+j*8]=j%3;
        byte[meta+j*8+1]=2*j%48;
        byte[meta+j*8+2]=mode==='same'?2*j%48:(2*j+1)%48;
        word.set([j+1,0x13570246,j*71,0x81234567+j],vector/4+4*j);
        word[(start+0xa000)/4+2*j]=j+4096;
    }
    word.set([src,src+2048,src+4096],table/4);
    if(mode==='unaligned')word[table/4]+=3;
    if(mode==='alias-source')word[table/4]=vector;
    if(mode==='alias-tag')word[table/4]=start+0xa000;
    if(mode==='alias-stack')word[table/4]=sp+16;
    if(mode==='bad-dest')word[table/4+2]=end-128;
    if(mode==='cross-page')word[table/4]=src+4096-8;
}
function enterUpload({e,word},mode,count){
    e.esp.value=sp;e.ebp.value=0;e.esi.value=0;e.edi.value=start+0xa010;
    e.ecx.value=obj;e.ebx.value=meta+2;e.edx.value=meta+10;
    e.eax.value=mode==='bad-source'?end-32:vector+32;
    e.flags.value=0x6d7;
    word[sp/4+8]=count;
}
function uploadSnapshot(cpu,mode,count,fuel){
    setupUpload(cpu,mode,count);
    enterUpload(cpu,mode,count);
    const {e,byte,run}=cpu;
    let pc;
    try{pc=run(upload,fuel)}catch(err){pc=err.message}
    e.saveXmm();
    return [pc,...names.map(k=>e[k].value),byte.slice(1024,1152),byte.slice(start,end)];
}
cases=0;
for(const mode of ['full','same','unaligned','alias-source','alias-tag','alias-stack','bad-dest','bad-source','cross-page']){
    for(const count of [1,4,9,16])for(let fuel=1;fuel<=count;fuel++){
        const [ref,actual]=cpus.map(cpu=>uploadSnapshot(cpu,mode,count,fuel));
        assert.deepEqual(actual,ref,mode+' with '+fuel+' of '+count+' upload iterations');
        cases++;
    }
}
assert(cpus[1].hooks.uploadBlocks.value>0);
console.log(cases,'C shader upload comparisons passed');
// Exercise the direct jump into the loop from the translated prologue.
// Unlinked and linked builds must yield on the same guest instruction.
for(const mode of ['full','alias-stack','bad-dest','second-fault']){
  const entered=cpus[1].hooks.uploadBlocks.value;
  for(const fuel of [1,2,3,4,7,11,18]){
    const results=cpus.map(cpu=>{
        setupUpload(cpu,mode,16);
        const {e,word,byte,run}=cpu;
        cpu.protect(obj&~4095,4096,3);
        word[(obj+36)/4]=desc;
        word.set([0,64,mode==='second-fault'?end-64:vector,start+0xa000,meta-4],desc/4);
        e.ecx.value=obj;e.esp.value=sp+72;e.flags.value=0x6d7;
        let pc;
        try{pc=run(0xbc6fa0,fuel)}catch(err){pc=err.message}
        if(mode==='full'&&fuel===18)assert.equal(pc,0xbc71c5);
        if(mode==='second-fault'&&fuel>=4){
            assert.equal(e.steps.value,3);
            assert.equal(e.fault.value,1);
        }
        return [pc,...names.map(k=>e[k].value),byte.slice(start,end)];
    });
    assert.deepEqual(results[0],results[1],mode+' upload prologue budget '+fuel);
  }
  if(mode==='full')assert.equal(cpus[1].hooks.uploadBlocks.value-entered,1+2+5+9+16,'direct upload entries');
}
console.log('28 upload prologue cases passed');
{
    const times=[[],[]],count=16,loops=12000;
    for(const cpu of cpus)setupUpload(cpu,'full',count);
    for(let j=0;j<14;j++){
        const k=(j^(j>>>1))&1,cpu=cpus[k];
        const t=performance.now();
        let pc;
        for(let l=0;l<loops;l++){
            enterUpload(cpu,'full',count);
            pc=cpu.run(upload,count);
        }
        times[k].push(performance.now()-t);
        assert.equal(pc,0xbc71c5);
    }
    console.log('upload Wasm vs C, ms',times.map(row=>row.sort((a,b)=>a-b)[3].toFixed(2)));
}

// Check the complete vector wrapper including its scratch image and all
// intermediate exits. A rejected preflight must retain the original trap.
function runClear(cpu,stack,input,fuel){
    setup(cpu,'empty',0);
    const {e,byte,word,run}=cpu;
    byte.fill(0x5a,start,end);
    for(let i=0;i<16&&input+i<end;i++)byte[input+i]=i*13+1;
    for(const [i,key] of regs.entries())e[key].value=0x342123+i;
    e.esp.value=stack;e.ecx.value=input;e.flags.value=0xed7;
    new DataView(word.buffer).setUint32(stack,0x310000,true);
    let result;
    try{result=run(0x40a480,fuel)}catch(err){result=err.message}
    e.saveXmm();
    return [result,...names.map(k=>e[k].value),byte.slice(1024,1152),byte.slice(start,end)];
}
const initial=cpus[1].hooks.clearBlocks.value;
let clearCases=0;
for(const stack of [sp,sp+1,sp+4,start+4096+12,start+64]){
    for(const input of [vector,vector+3,vector-8,stack-16,stack-70,stack-110,stack,stack+4,end-16,end-12,end]){
        for(const fuel of [1,2,3,4]){
            const results=cpus.map(cpu=>runClear(cpu,stack,input,fuel));
            assert.deepEqual(results[0],results[1],'vector stack '+stack+' input '+input+' budget '+fuel);
            clearCases++;
        }
    }
}
assert(cpus[1].hooks.clearBlocks.value>initial);
console.log(clearCases,'vector wrapper comparisons passed');
{
    const times=[[],[]],loops=50000;
    for(const cpu of cpus)runClear(cpu,sp,vector,3);
    for(let j=0;j<14;j++){
        const k=(j^(j>>1))&1,{e,run}=cpus[k];
        const t=performance.now();
        let pc;
        for(let l=0;l<loops;l++){
            e.esp.value=sp;e.ecx.value=vector;
            pc=run(0x40a480,3);
        }
        times[k].push(performance.now()-t);
        assert.equal(pc,0x310000);
    }
    console.log('vector wrapper Wasm vs C, ms',times.map(row=>row.sort((a,b)=>a-b)[3].toFixed(2)));
}
