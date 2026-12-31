// Exercise secondary-buffer wrap, volume, movie boundaries and underrun reporting.
import assert from 'node:assert/strict';
import {directSound} from '../runtime/sound.mjs';

let Output,device,secondary;
globalThis.sampleRate=48000;
globalThis.AudioWorkletProcessor=class {
    constructor(){this.port={postMessage:()=>{}}}
};
globalThis.registerProcessor=(name,processor)=>{Output=processor};
await import('../runtime/pcm.mjs');
const mixer=new Output();
const send=data=>mixer.port.onmessage({data});
const byte=new Uint8Array(16384);
const words=new Uint32Array(byte.buffer);
const put=(p,v)=>words[p>>>2]=v;
const u32=p=>words[p>>>2];
const sound=directSound({
    byte,put,u32,check:p=>p,alloc:()=>4096,release:()=>{},
    com(name,id,n,vtable){
        if(name==='IDirectSound8'){device=vtable;return 1}
        secondary=vtable;return 2;
    }
});
const render=n=>{
    const left=new Float32Array(n),right=new Float32Array(n);
    assert.equal(mixer.process([],[[left,right]]),true);
    return [left,right];
};
sound.attach(send);
sound.create();
words.set([20,0,32,0,128],64/4);
words.set([0x20001,48000,192000,0x100004],128/4);
assert.equal(device[3][2](1,64,256,0),0);
const call=(slot,...args)=>secondary[slot][2](2,...args);
assert.equal(call(11,28,8,260,264,268,272,0),0);
const [p1,n1,p2,n2]=words.slice(65,69);
assert.deepEqual([p1,n1,p2,n2],[4124,4,4096,4]);
new Int16Array(byte.buffer,p1,2).set([0,-16384]);
new Int16Array(byte.buffer,p2,2).set([0,8192]);
assert.equal(call(19,p1,n1,p2,n2),0);
assert.equal(sound.stats.peak,16384);
assert.equal(call(13,28),0);
assert.equal(call(12,0,0,1),0);
const b=sound.buffers.get(2);
Atomics.store(b.control,0,7);
send({id:2,control:b.control.buffer,data:b.pcm.buffer,rate:b.rate});
const [left,right]=render(2);
assert.deepEqual([...left],[0,0]);
assert.deepEqual([...right],[-.5,.25]);
assert.equal(call(15,-10000),0);
assert(render(8)[1].every(v=>v===0));
assert.equal(call(18),0);
send({movie:new Int16Array([8192,-8192,16384,-16384]).buffer});
send({end:true});
assert.deepEqual([...render(3)[0]],[.25,.5,0]);
assert.equal(mixer.underruns,0);
// A stream starvation without an end message must still count.
send({movie:new Int16Array(12800).buffer});
render(6500);
assert.equal(mixer.underruns,1);
console.log('Stereo ring wrap, volume, stop, movie drain and starvation checks passed');
send({movie:new Int16Array([8192,-8192,16384,-16384,123,456]).buffer});
send({end:true,trim:4});
assert.deepEqual([...render(2)[0]],[.25,0]);
assert.equal(mixer.underruns,1);
send({movie:new Int16Array(12800).buffer});
render(1200);
send({end:true,trim:12000});
assert.equal(mixer.read,mixer.write);
render(1200);
assert.equal(mixer.underruns,1);
console.log('Prefetched audio trimmed at the pause without rewinding consumed samples');

// A static loop should not count. Start streaming with a split write,
// then refresh only the first half of the ring before the second pass.
words[18]=1024;
assert.equal(device[3][2](1,64,256,0),0);
assert.equal(call(12,0,0,1),0);
mixer.sources.get(2).index=0;
render(512);
assert.equal(mixer.checked,0);
function update(off,n){
    assert.equal(call(11,off,n,260,264,268,272,0),0);
    assert.equal(call(19,...words.slice(65,69)),0);
}
update(512,1024);
render(256);
update(0,512);
render(256);
assert.deepEqual([mixer.checked,mixer.repeats],[2,1]);
update(0,1024);
render(256);
assert.deepEqual([mixer.checked,mixer.repeats],[4,1]);
console.log('Streaming PCM distinguishes a missed refresh from static loops and fresh writes');
