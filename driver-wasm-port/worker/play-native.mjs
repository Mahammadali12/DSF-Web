import {lowerModelDetail} from '../runtime/detail.mjs';
import {mountProfile} from './profile.mjs';
import {createDraw} from './draw.mjs';
import {inputRing} from './shared.mjs';

export async function play(cpu,hooks,options){
    const renderer=new Worker('./renderer-worker.mjs',{type:'module'});
    const input=inputRing(options.input);
    await mountProfile(cpu.files,m=>postMessage(m));
    if(options.benchmark)await (await import('/tests/free-drive.mjs')).seedProfile(cpu.files);
    const draw=createDraw(cpu,renderer,options.canvas,options);
    function failed(message){
        Atomics.compareExchange(draw.flags,2,0,1);
        postMessage({event:'error',message});
    }
    renderer.onerror=e=>failed(e.message||'Cannot start renderer');
    renderer.onmessage=({data})=>data.event==='error'?failed(data.message):postMessage(data);
    cpu.video.attach(cpu.d3d9.video,options.audit?m=>postMessage(m):undefined);
    cpu.d3d9.attach(draw);
    cpu.activate();
    if(options.port){
        options.port.onmessage=({data})=>postMessage(data);
        cpu.sound.attach(m=>options.port.postMessage(m));
    }
    const turn=new MessageChannel();
    const yieldTurn=()=>new Promise(r=>{turn.port1.onmessage=r;turn.port2.postMessage(0)});
    let last=0,countStart,readCounts;
    while(!Atomics.load(draw.flags,2)){
        input.drain(m=>cpu.input.input(m));
        if(cpu.startCount){
            cpu.startCount=false;
            cpu.counts.fill(0);
            countStart=draw.stats.frame;
            readCounts=cpu.countApis();
        }
        const r=await cpu.execute(200000);
        if(r.reason!=='Budget')throw Error(JSON.stringify(r).slice(0,3000));
        if(countStart!==undefined&&draw.stats.frame-countStart>=90){
            postMessage({event:'dispatch',from:countStart,to:draw.stats.frame,
                apis:readCounts().slice(0,64),...cpu.entryCounts()});
            countStart=undefined;
        }
        const now=performance.now();
        if(now-last>2000){
            if(options.lowDetail&&!draw.stats.lowDetail)draw.stats.lowDetail=lowerModelDetail(cpu,draw.stats);
            const {blocks,pc,apiCalls,video}=r;
            const {wasmMs,apiMs}=options.breakdown?r:{};
            postMessage({event:'progress',clock:cpu.clock.stats(),pc,blocks,apiCalls,wasmMs,apiMs,video,threads:r.scheduler.threads.map(t=>t.blocks),sound:cpu.sound.stats,files:[...cpu.files.local].map(([k,v])=>[k.split(String.fromCharCode(92)).pop(),v.size]),cCalls:hooks.calls.value,lookupBlocks:hooks.lookupBlocks.value>>>0,uploadBlocks:hooks.uploadBlocks.value>>>0,clearBlocks:hooks.clearBlocks?.value>>>0,draw:draw.stats});
            last=now;
        }
        await yieldTurn();
    }
}
