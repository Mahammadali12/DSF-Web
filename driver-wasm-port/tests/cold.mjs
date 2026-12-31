// Check module offsets, out-of-order loading, integrity and real guest return.
import assert from 'node:assert/strict';
import {readFileSync as read} from 'node:fs';
import {bind,coldLoader} from '../runtime/core.mjs';
const prefix=process.env.DSF_EXTENDED?'build/x86':'build';
const layout=JSON.parse(read(prefix+'/layout.json'));
const {modules,probe}=layout.cold;
assert(modules.length>1&&probe);
const bytes=path=>Uint8Array.from(read(path)).buffer;
const index=new Uint32Array(bytes(prefix+'/cold.bin'));
const c=bind(new WebAssembly.Module(read('build/driver.wasm')),layout,new Uint32Array(bytes('build/dispatch.bin')));
c.mapPE(read('../Driver.exe'));
const {e,word}=c;
const sp=0x2f0000;
c.protect(sp,4096,3);
e.esp.value=sp;word[sp/4]=0x310000;
assert.equal(e.run(probe,1),probe);
assert.equal(e.steps.value,0);
const start=e.blocks.length;
for(const va of [0x77e9c4,0xb216c0]){
    assert(index.includes(va)||word[(layout.limit>>>2)+va-layout.lo],va.toString(16));
}
let reads=0,corrupt=true;
const extra=coldLoader(c,async path=>{
    const index=path.match(/cold-(\d+)[.]wasm$/);
    const extra=path.endsWith('cold.bin')||index&&Number(index[1])>=layout.cold.firstExtra;
    const buf=bytes(extra?prefix+'/'+path.split('/').at(-1):'.'+path);
    reads++;
    if(corrupt&&path.endsWith('.wasm'))new Uint8Array(buf)[0]^=1;
    return buf;
});
assert(!await extra.link(layout.entry));
assert(!await extra.link(0x70000000));
assert.equal(reads,0);
await assert.rejects(extra.link(index.at(-1)),/Mismatched/);
assert.equal(word[(layout.limit>>>2)+index.at(-1)-layout.lo],0);
assert.equal(e.blocks.length,start+index.length);
corrupt=false;
for(const m of modules.slice().reverse()){
    const va=index[m.offset-start];
    assert(await extra.link(va));
    assert(!await extra.link(va));
    assert.equal(word[(layout.limit>>>2)+va-layout.lo],m.offset);
    assert.equal(typeof e.blocks.get(m.offset+m.count-1),'function');
}
assert.equal(extra.stats.blocks,index.length);
assert.equal(extra.stats.loaded,modules.length);
assert.equal(e.run(probe,1),0x310000);
assert.equal(e.steps.value,1);
assert.equal(e.esp.value,sp+4);
if(process.env.DSF_EXTENDED){
    // Run the actual two-store audio loop. The first 8 samples and the
    // second 8 travel through different XMM registers.
    assert(index.includes(0xc70030));
    const input=new Float32Array(c.byte.buffer,sp+128,16);
    const output=new Int16Array(c.byte.buffer,sp+256,16);
    input.set([-Infinity,NaN,-32769,-32768,-3.5,-2.5,-0.25,0.25,
        0.5,1.5,2.5,32766.9,32768,2147483520,2147483648,Infinity]);
    function nearest(x){
        const base=Math.floor(x);
        if(x-base===0.5)return base+(base&1);
        return Math.round(x);
    }
    const rounds=[nearest,Math.floor,Math.ceil,Math.trunc];
    for(const [mode,round] of rounds.entries()){
        e.mxcsr.value=0x1f80|(mode<<13);
        new Float32Array(c.byte.buffer,1024,4).fill(1);
        e.loadXmm();
        e.eax.value=sp+176;e.ecx.value=1;e.edx.value=sp+256;
        output.fill(123);
        assert.equal(e.run(0xc70030,1),0xc70077);
        const expected=Int16Array.from(input,x=>{
            const n=round(x);
            if(!Number.isFinite(n)||n>=2147483648)return -32768;
            return Math.max(-32768,Math.min(n,32767));
        });
        assert.deepEqual(output,expected,'audio conversion mode '+mode);
    }
    e.mxcsr.value=0x1f80;
    console.log('64 mixer lanes passed all four rounding modes, overflow and NaN checks');
    for(const [entry,table] of [[0xc28a0c,0xc28ae0],[0xc2a72c,0xc2a800]]){
        for(let n=0;n<8;n++){
            const src=sp+128,dst=sp+256;
            for(let j=0;j<8;j++){
                word[(src>>>2)-j]=0x12340000+j;
                word[(dst>>>2)-j]=0;
            }
            e.esi.value=src;e.edi.value=dst;e.ecx.value=n;e.edx.value=0;
            const branch=e.run(entry,1);
            assert.equal(branch,word[(table>>>2)-n]);
            assert.equal(e.run(branch,1),word[(table+0x50)>>>2]);
            for(let j=0;j<8;j++)assert.equal(word[(dst>>>2)-j],j<n?0x12340000+j:0);
        }
    }
    console.log('16 reverse copy jump-table cases passed');
    // Exercise the entire copy routines, including both one-based alignment
    // tables, overlapping ranges and the byte tails after the unrolled copies.
    const addr=sp+512,stack=sp+2048,ret=0x310000;
    const area=c.byte.subarray(addr,addr+512);
    const initial=Uint8Array.from(area,(_,i)=>(i*73+11)&255);
    let cases=0;
    for(const entry of [0xc28820,0xc2a540]){
        for(let n=0;n<=80;n++)for(let align=0;align<4;align++){
            for(const offset of [-96,-3,0,1,5,96]){
                const dst=128+align,src=dst-offset;
                area.set(initial);
                const expected=initial.slice();
                expected.copyWithin(dst,src,src+n);
                word.set([ret,addr+dst,addr+src,n],stack/4);
                e.esp.value=stack;e.flags.value=514;
                const next=e.run(entry,256);
                assert.equal(next,ret,'copy stopped at '+next.toString(16)+' length '+n+' alignment '+align+' offset '+offset);
                assert.equal(e.esp.value,stack+4);
                assert.equal(e.eax.value,addr+dst);
                assert.equal(e.flags.value&1024,0);
                assert.deepEqual(area,expected);
                cases++;
            }
        }
    }
    console.log(cases,'full copy and overlap cases passed');
}
console.log('Linked',modules.length,'side modules and',index.length,'entries. Guest RET, integrity and slot checks passed.');
