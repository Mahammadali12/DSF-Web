// Development-only guest sampling. This estimates block frequency and API
// density during 3D work without patching game memory or tracking every call.
import {writeFileSync} from 'node:fs';
export function profile(cpu){
    const counts=new Map(),api=new Map(),frames=[];
    const {execute}=cpu;
    const threads=new Map();
    function sample(r){
        const id=r.scheduler.current;
        if(!threads.has(id))threads.set(id,{samples:0,pcs:new Map(),lastCalls:new Map()});
        const thread=threads.get(id);
        thread.samples++;
        add(thread.pcs,r.pc);
        // trace is process-wide. The previous call can belong to another thread.
        if(r.trace.length)add(thread.lastCalls,r.trace.at(-1).join('@'));
    }
    let samples=0,scene=0,framesSeen=0,previous,indirect=0,seed=273,size=0;
    const add=(m,k,v=1)=>m.set(k,(m.get(k)||0)+v);
    const dump=()=>{
        const ranked=m=>[...m].sort((a,b)=>b[1]-a[1]).slice(0,200);
        const byThread=Object.fromEntries(Array.from(threads,([id,t])=>[id,{
            samples:t.samples,pcs:ranked(t.pcs),lastCalls:ranked(t.lastCalls)}]));
        writeFileSync('build/hot.json',JSON.stringify({samples,scene,indirect,frames,api:ranked(api),pcs:ranked(counts),byThread},null,2));
    };
    cpu.execute=async budget=>{
        let r;
        while(budget>0){
            // Vary the sampling period to avoid synchronization with short loops.
            seed=(Math.imul(seed,1664525)+1013904223)>>>0;
            const batch=Math.min(budget,size>740000000?3000+(seed&4095):2000000);
            r=await execute(batch);
            const {blocks,apiCalls,graphics:g,wasmMs,apiMs}=r;
            size=blocks+apiCalls;budget-=batch;
            if(size>740000000){
                const pc=+r.pc;
                if(previous&&g.presents!==previous.presents){
                    const draws=g.draws-previous.draws;
                    scene=draws>=150;
                    if(scene){
                        frames.push([blocks,draws,blocks-previous.blocks,apiCalls-previous.apiCalls,
                            wasmMs-previous.wasmMs,apiMs-previous.apiMs,r.video.opened]);
                        if(++framesSeen%40===0)dump();
                    }
                }
                if(!previous||g.presents!==previous.presents)
                    previous={presents:g.presents,draws:g.draws,blocks,apiCalls,wasmMs,apiMs};
                if(scene){
                    if(r.video.opened>=3&&r.video.closed===r.video.opened&&blocks>1300000000)sample(r);
                    samples++;
                    if(pc>=0x48000000)indirect++;else add(counts,r.pc);
                    if(r.trace.length)add(api,r.trace.at(-1)[0]);
                }
            }
            if(r.reason!=='Budget')break;
        }
        if(framesSeen)dump();
        return r;
    };
}
