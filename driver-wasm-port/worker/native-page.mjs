import {inputRing} from './shared.mjs';
import {controls} from '../runtime/controls.mjs';

const params=new URLSearchParams(location.search);
const dispatch=params.has('dispatch')&&params.has('audit');
const phase1=params.has('audit')&&params.has('phase1');
const fixed=params.has('audit')&&(params.has('benchmark')||params.has('phase1'));
const benchmark=fixed||params.has('audit')&&params.has('free');
const status=document.querySelector('output');
const canvas=document.querySelector('canvas');
const worker=new Worker(params.has('full')?'/worker/full-worker.mjs':'/worker/x86-worker.mjs',{type:'module'});
const report=data=>{
    window.latest=data;
    if(data.event==='saveError'){
        status.hidden=false;status.textContent='Could not save the profile · '+data.message;
        window.saveError=data;
    }
    if(data.event==='saved'&&data.key.endsWith('autosave.dat'))window.saveHash=data.hash;
    if(data.event==='restored'&&data.key.endsWith('autosave.dat')&&params.has('restore')&&params.has('audit')){
        const ok=data.hash===sessionStorage.getItem('savedHash');
        report({event:ok?'finished':'error',message:ok?'Restored matching autosave':'Autosave mismatch',size:data.size});
    }
    if(data.event==='frame'){
        if(!window.saveError)status.hidden=true;
        if(!data.driving&&data.draws<300&&data.frame%60&&data.frame!==1)return;
    }
    if(params.has('audit'))fetch('/audit',{method:'POST',body:JSON.stringify(data)});
    if(dispatch&&data.event==='throttle')worker.postMessage({kind:'count'});
    if(data.event==='entry')status.textContent='Starting game…';
    if(data.event==='startup')status.textContent='Startup · '+data.reason+' · '+data.pc;
    if(data.event==='progress')window.progress=data;
    if(data.event==='error'){status.hidden=false;status.textContent=data.message}
};
worker.onmessage=({data})=>report(data);
worker.onerror=e=>report({event:'error',message:e.message||'Worker failed to load'});
const input=inputRing();
controls({postMessage(m){if(!input.push(m))worker.postMessage(m)}});
const offscreen=canvas.transferControlToOffscreen();
let port;
const muted=params.get('DSF_MUTE')==='1'||params.has('mute');
if(!muted&&!params.has('entry')){
    try{
        const context=new AudioContext({sampleRate:48000});
        const resume=()=>context.resume();
        for(const name of ['pointerdown','keydown'])addEventListener(name,resume,{once:true});
        await context.audioWorklet.addModule('/runtime/pcm.mjs');
        const output=new AudioWorkletNode(context,'driver-pcm',{outputChannelCount:[2]});
        output.connect(context.destination);
        port=output.port;
    }catch(e){console.warn(e)}
}
if(params.has('audit'))report({event:'audioOutput',muted,connected:!!port});
worker.postMessage({kind:'start',entryOnly:params.has('entry'),baseline:params.has('baseline'),input:input.buffer,
    canvas:offscreen,benchmark,fixed,phase1,dispatch,audit:params.has('audit'),breakdown:params.has('breakdown'),
    lowDetail:params.has('lowDetail'),port},port?[offscreen,port]:[offscreen]);
canvas.ondblclick=()=>canvas.requestFullscreen();

// The test origin alone enables navigation. Use the same DOM and input queue as play.
const observeStory=params.has('story');
const cinematic=params.has('cinematic')||observeStory;
if(cinematic&&params.has('audit')){
    // Keep the main page observable even if either worker stalls mid-movie.
    let frame=0,previous=0;
    worker.addEventListener('message',({data})=>{
        if(data.event==='frame')frame=data.frame;
    });
    setInterval(()=>{
        if(previous===frame)report({event:'stalled',frame,visibility:document.visibilityState,
            pc:window.progress?.pc,decoded:window.progress?.video.decoded});
        previous=frame;
    },10000);
}
if(params.has('audit')&&(benchmark||params.has('drive')||params.has('menu')||cinematic)){
    let menu=0,last=0,held,world=0,started;
    let playing=false,ended=false,closedAt,pausedAt,postClose=0;
    const tap=(code,down)=>window.dispatchEvent(new KeyboardEvent(down?'keydown':'keyup',{code}));
    worker.addEventListener('message',({data:d})=>{
        if(cinematic&&d.event==='movieOpen'&&d.id===3){
            playing=true;
            if(held){tap(held,false);held=null}
        }
        if(cinematic&&d.event==='moviePause'&&d.id===3)pausedAt=d.paused?d.frame:undefined;
        if(cinematic&&d.event==='movieClose'&&d.id===3){
            ended=d.ordered&&d.decoded===d.frames&&d.last===d.frames;
            if(observeStory&&d.ordered&&d.last===d.decoded&&(ended||pausedAt===d.last)){
                closedAt=d.last;
                report({event:'storyTransition',closedAt,pausedAt,fullMovie:ended});
            }else if(!ended)report({event:'error',message:'Story cinematic closed before playing every frame'});
        }
        if(d.event!=='frame')return;
        const {draws,frame}=d;
        if(playing){
            if(observeStory){
                if(closedAt&&draws>1000&&++postClose===120)
                    report({event:'finished',frame,draws,closedAt,fullMovie:ended,postClose});
            }else if(ended&&draws>1000)report({event:'finished',frame,draws,message:'Story cinematic returned to gameplay'});
            return;
        }
        if(held&&frame>=last+8){tap(held,false);held=null}
        if(!menu&&window.progress?.video.closed>=1&&draws>=10&&draws<=14)menu=frame;
        if(!menu)return;
        const delta=frame-menu;
        const code=delta===100?'ArrowDown':delta===180?'ArrowUp':
          (delta>=260&&frame-last>=(window.progress?.video.opened>=3?22:90)&&(benchmark||draws<1000)?'Enter':null);
        if(benchmark&&d.driving){
            if(started===undefined){
                started=d.time;
                if(phase1){
                    if(held){tap(held,false);held=null}
                    worker.postMessage({kind:'phase1',frame});
                }else tap('ArrowUp',true);
                report({event:'throttle',frame});
            }
            world++;
            if(phase1){
                // Warm 180 driving Presents and leave time for GPU reports.
                if(world===1200)report({event:'finished',frame,world,draws});
                return;
            }
            if(params.has('free')?world===120:world>=9001&&d.time-started>=300000)report({event:'finished',frame,world,draws});
            return;
        }
        if(benchmark&&d.select&&!held&&frame-last>=20){
            last=frame;held='ShiftLeft';tap(held,true);report({event:'input',code:held,frame});
            return;
        }
        if(!benchmark&&draws>1000&&window.progress?.video.closed>=3)world++;
        if(code&&!held&&!world){
            tap(code,true);last=frame;held=code;
            report({event:'input',code,frame,draws});
        }
        if(world===1&&draws>1000){tap('ArrowUp',true);report({event:'throttle',frame})}
        if(world===120&&params.has('drive')&&window.saveHash){
            sessionStorage.setItem('savedHash',window.saveHash);
            location.replace('/?audit&restore');
        }else if((params.has('menu')&&delta===245)||world===120)
            report({event:'finished',frame,world,draws});
    });
}

if(params.has('fps')){
    const fps=document.createElement('output');
    fps.style.cssText='top:0;right:0;background:#0009;padding:.4em;font:14px monospace';
    document.body.append(fps);
    let frames=0,start;
    worker.addEventListener('message',({data})=>{
        if(data.event!=='frame')return;
        start??=data.time;
        const elapsed=data.time-start;
        if(elapsed>=1000){
            fps.textContent=(1000*frames/elapsed).toFixed(1)+' FPS · '+data.draws+' draws';
            start=data.time;frames=0;
        }
        frames++;
    });
}
