// Run the real WebGL worker on a disposable origin with each malformed
// packet followed by a valid Present. No game state or assets are needed.
import {frameQueue} from '/worker/shared.mjs';

const report=data=>fetch('/audit',{method:'POST',body:JSON.stringify(data)});
const q=frameQueue();
function invalid(code){
    if(code===-1)return new Uint32Array([3]); // truncated header
    if(code===-2)return new Uint32Array([0,0,0]); // unknown op
    if(code===-3)return new Uint32Array([3,1,0,0]); // trailing data
    if(code===-4)return new Uint32Array([13,0,0]); // missing draw
    const bytes=4+392+144; // tag, Pipeline, Batch
    const p=new Uint32Array((12+bytes)/4);
    p.set([13,0,bytes,code===-5?0:1]); // invalid tag or absent geometry
    if(code===-6||code===-7)p[(12+4+72)/4]=code===-6?257:1;
    return p;
}
async function probe(code){
    q.flags.fill(0);
    const worker=new Worker('/worker/renderer-worker.mjs',{type:'module'});
    const canvas=new OffscreenCanvas(960,540);
    let presents=0,errors=0;
    try{
        const message=await new Promise((resolve,reject)=>{
            worker.onerror=e=>reject(Error(e.message));
            worker.onmessage=({data})=>{
                if(data.event==='renderer'){
                    const packets=[invalid(code),new Uint32Array([3,1,0])];
                    packets.forEach((packet,slot)=>{
                        q.slots[slot].set(new Uint8Array(packet.buffer));
                        Atomics.store(q.flags,slot,packet.byteLength);
                        worker.postMessage({slot});
                    });
                }
                if(data.event==='frame')presents++;
                if(data.event==='error'){errors++;resolve(data.message.split('\n')[0])}
            };
            worker.postMessage({canvas,shared:q.buffer},[canvas]);
        });
        // Let queued messages arrive even on a worker that failed to stop.
        await new Promise(resolve=>setTimeout(resolve,100));
        const stopped=Atomics.load(q.flags,2);
        const pass=stopped===code&&presents===0&&errors===1&&message.includes('_submit returned '+code);
        await report({event:'packet',code,message,stopped,presents,errors,pass});
        return pass;
    }finally{worker.terminate()}
}
try{
    let passed=0;
    for(let i=1;i<=8;i++)passed+=await probe(-i);
    await report({event:passed===8?'finished':'error',passed,total:8});
}catch(e){await report({event:'error',message:String(e)})}
