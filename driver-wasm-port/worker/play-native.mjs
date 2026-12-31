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
    if(options.breakdown){
        let prev,anchor;
        const trace=new Map([[0,true],[120,false],[300,true],[360,false],[540,true],
            [600,false],[780,true],[840,false],[1020,true],[1080,false]]);
        cpu.onFrame(current=>{
            const {frame}=current;
            // Apply the pedal changes at guest Present boundaries.
            if(options.phase1&&cpu.startTrace!==undefined){
                anchor??=frame;
                const index=frame-anchor;
                if(trace.has(index)){
                    const down=trace.get(index);
                    cpu.input.input({kind:'key',scan:200,vk:38,down});
                    postMessage({event:'pedal',frame,index,down});
                }
            }
            if(frame!==draw.stats.frame)throw Error('D3D and serializer frame numbers differ');
            const {encodeMs,waitMs}=draw.stats;
            if(prev&&(anchor!==undefined||draw.stats.draws>300)){
                const queueMs=waitMs-prev.waitMs,encode=encodeMs-prev.encodeMs;
                postMessage({event:'cost',frame,guestMs:current.wasmMs-prev.wasmMs,
                    apiMs:current.apiMs-prev.apiMs-encode,serializeMs:encode-queueMs,queueMs,
                    calls:current.apiCalls-prev.apiCalls,blocks:current.blocks-prev.blocks,
                    clock:cpu.clock.stats(),draws:draw.stats.draws});
            }
            prev={...current,encodeMs,waitMs};
        });
    }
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
            if(options.fixed)postMessage({event:'scheduler',frame:draw.stats.frame,
                pc:r.pc,flags:Array.from(draw.flags),trace:r.trace,states:cpu.tasks.threads.map(t=>({
                    id:t.id,pc:t===cpu.tasks.current?r.pc:'0x'+(t.pc>>>0).toString(16),
                    state:t.exit!==undefined?'exited':t.suspended?'suspended':t.wait?'waiting':
                        t===cpu.tasks.current?'running':'runnable',wait:t.wait?.reason,blocks:t.blocks}))});
            if(options.lowDetail&&!draw.stats.lowDetail)draw.stats.lowDetail=lowerModelDetail(cpu,draw.stats);
            const {blocks,pc,apiCalls,video}=r;
            const {wasmMs,apiMs}=options.breakdown?r:{};
            postMessage({event:'progress',clock:cpu.clock.stats(),pc,blocks,apiCalls,wasmMs,apiMs,video,threads:r.scheduler.threads.map(t=>t.blocks),sound:cpu.sound.stats,files:[...cpu.files.local].map(([k,v])=>[k.split(String.fromCharCode(92)).pop(),v.size]),...(hooks?{lookupBlocks:hooks.lookupBlocks.value>>>0,uploadBlocks:hooks.uploadBlocks.value>>>0,clearBlocks:hooks.clearBlocks?.value>>>0}:{engine:'whole'}),draw:draw.stats});
            last=now;
        }
        await yieldTurn();
    }
}
