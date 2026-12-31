// Attach a waiting producer to each slot and verify publication of the reason.
import {frameQueue} from '../worker/shared.mjs';
import assert from 'node:assert/strict';
for(let code=-1;code>=-8;code--){
    const q=frameQueue(),writer=frameQueue(q.buffer);
    const slots=[0,1];
    const waits=slots.map(slot=>{
        Atomics.store(writer.flags,slot,12);
        return Atomics.waitAsync(writer.flags,slot,12,1000).value;
    });
    q.stop(code);
    assert.deepEqual(await Promise.all(waits),['ok','ok']);
    for(const slot of slots)assert.throws(()=>writer.acquire(slot),new RegExp('_submit returned '+code+'$'));
}
console.log('16 slot waits woke and all 16 subsequent acquires rejected with the original code');
