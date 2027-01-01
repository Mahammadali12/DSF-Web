// Exercise the real linked guest module without running the game or touching saves.
import assert from 'node:assert/strict';
import {readFileSync as read} from 'node:fs';
import {createHash} from 'node:crypto';
import {bindWhole} from '../../driver-wasm-port/runtime/whole.mjs';

const dir='driver-wasm-port/build/x86/';
const layout=JSON.parse(read(dir+'full.json'));
const bytes=read(dir+'full.wasm');
assert.equal(createHash('sha256').update(bytes).digest('hex'),layout.whole);
const module=new WebAssembly.Module(bytes);
assert.deepEqual(WebAssembly.Module.imports(module),[{module:'env',name:'fault',kind:'function'}]);
const e=bindWhole(module);
const words=new Uint32Array(e.memory.buffer),floats=new Float32Array(e.memory.buffer);
const probe=Object.fromEntries([...read('.bench/4b/'+process.argv[2]+'/probe.h','utf8')
    .matchAll(/#define (\w+) (\d+)u/g)].map(([,k,v])=>[k,Number(v)]));
const sp=0x1fff00,exit=0x48000040;
const first={teb:0x300000,saved:{esp:sp}},second={teb:0x39000000,saved:{esp:0x39100000}};
e.restoreThread(first);
e.eax.value=probe.LEAF;
words[sp>>>2]=exit;
const dst=e.run(probe.CALLER,1);
assert.equal(e.steps.value,1);
assert.equal(dst,probe.LEAF);
assert.equal(e.esp.value,sp-4);
e.saveThread(first);
e.restoreThread(second);
assert.equal(e.fs.value,second.teb);
assert.equal(e.eax.value,0);
e.edi.value=0xfeedf00d;
e.saveThread(second);
e.restoreThread(first);
assert.equal(e.fs.value,first.teb);
assert.equal(e.eax.value,probe.LEAF);
assert.equal(e.run(dst,32),exit);
assert.equal(e.esp.value,sp+4);
assert.equal(e.eax.value,probe.RESULT);
second.saved.eax=258;
e.restoreThread(second);
assert.equal(e.edi.value,0xfeedf00d);
assert.equal(e.eax.value,258);

// Reproduce the menu audio deadline comparison with an inexact quotient.
// Use both branch outcomes. The second MOVSS stores the clamped value.
const obj=0x2200000,stream=obj+0x200;
words[(obj+0x58)>>>2]=stream;
words[(obj+0x60)>>>2]=1;
words[(stream+0x78)>>>2]=1;
floats[(obj+0x90)>>>2]=1;
floats[0x1d71a74>>>2]=3;
for(const delta of [1,3,4]){
    e.restoreThread({teb:first.teb,saved:{esp:sp}});
    e.ecx.value=obj;
    words[(stream+0x48)>>>2]=delta;
    words[sp>>>2]=exit;
    assert.equal(e.run(0xc9f2c0,100),exit);
    assert.equal(e.esp.value,sp+4);
    assert.equal(floats[(sp-8)>>>2],Math.fround(Math.max(0,1-delta/3)));
}
assert.throws(()=>e.run(probe.BAD,1),/Full translation fault 2/);
console.log(layout.whole,'interrupted indirect call, 2 contexts, 3 audio comparisons, 1 negative control passed');
