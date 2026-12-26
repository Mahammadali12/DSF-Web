// Check module offsets, out-of-order loading, integrity and real guest return.
import assert from 'node:assert/strict';
import {readFileSync as read} from 'node:fs';
import {bind,coldLoader} from '../runtime/core.mjs';
const layout=JSON.parse(read('build/layout.json'));
const {modules,probe}=layout.cold;
assert(modules.length>1&&probe);
const bytes=path=>Uint8Array.from(read(path)).buffer;
const index=new Uint32Array(bytes('build/cold.bin'));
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
    const buf=bytes('.'+path);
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
console.log('Linked',modules.length,'side modules and',index.length,'entries. Guest RET, integrity and slot checks passed.');
