import {boot} from './host.mjs';
import assert from 'node:assert/strict';
import {guestClock} from '../runtime/process.mjs';

const cpu=await boot({fixed:true});
const {clock,word,services}=cpu;
const call=(key,...args)=>services.get(key).fn(...args);
const kernel=(name,...args)=>call('kernel32.dll!'+name,...args);
const base=kernel('HeapAlloc',kernel('GetProcessHeap'),8,512);
const d3d=call('d3d9.dll!Direct3DCreate9',32);
word.set([960,540,22],base/4);
assert.equal(call('idirect3d9!CreateDevice',d3d,0,1,1,0,base,base+64),0);
const dev=word[base/4+16];
assert.equal(call('idirect3ddevice9!GetSwapChain',dev,0,base+68),0);
const chain=word[base/4+17];
const qpc=()=>{
    kernel('QueryPerformanceCounter',base+72);
    return new DataView(cpu.byte.buffer).getBigUint64(base+72,true);
};
const epoch=clock.date();
assert.equal(qpc(),0n);
for(let i=0;i<1000;i++){
    if(i%2)call('idirect3dswapchain9!Present',chain);
    else call('idirect3ddevice9!Present',dev);
    assert.equal(qpc(),BigInt(i+1)*33300n);
}
assert.equal(kernel('GetTickCount'),33300);
assert.equal(call('winmm.dll!timeGetTime'),33300);
assert.equal(clock.date()-epoch,33300);
kernel('Sleep',12000);
assert.equal((await cpu.execute(1)).reason,'Budget');
assert.equal(qpc(),45300000n);
const event=kernel('CreateEventW',0,0,0,0);
kernel('WaitForSingleObject',event,7);
assert.equal((await cpu.execute(1)).reason,'Budget');
assert.equal(qpc(),45307000n);
assert.deepEqual(clock.stats(),{fixed:true,frames:1000,ticks:45307000,idle:12007000});
// A zero-timeout spin never consumes the event. A scheduler yield can
// advance virtual time only if every other thread is blocked too.
for(let i=0;i<63;i++)assert.equal(kernel('WaitForSingleObject',event,0),258);
assert.equal(qpc(),45307000n);
kernel('WaitForSingleObject',event,0);
assert.equal(cpu.tasks.current.wait.reason,'idle poll');
assert.equal((await cpu.execute(1)).reason,'Budget');
assert.equal(qpc(),45308000n);
kernel('SetEvent',event);
assert.equal(kernel('WaitForSingleObject',event,0),0);
const normal=guestClock();
const t=normal.now();
normal.present();
assert.throws(()=>normal.wake(1));
await new Promise(r=>setTimeout(r,10));
assert(normal.now()>t);
assert.equal(normal.stats().frames,0);
console.log('1000 Presents, both D3D paths, 12007 ms timed waits, 1 ms idle poll and realtime isolation passed');
