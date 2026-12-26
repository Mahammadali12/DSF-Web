import {controls} from './controls.mjs';
const out=id=>document.getElementById(id);
const format=n=>n.toLocaleString('en-US');
let displayed=0;
const samples=window.sceneSamples=[];
function update(r){
    out('blocks').textContent=format(r.blocks);
    out('calls').textContent=format(r.apiCalls);
    out('address').textContent=r.pc;
    out('threads').textContent=r.scheduler.threads.length;
    out('decoded').textContent=format(r.video.decoded);
    out('draws').textContent=format(r.graphics.draws);
    out('unlocks').textContent=format(r.sound.unlocks);
    if(r.video.decoded){
        out('movie').hidden=false;
        out('detail').textContent=r.video.opened>r.video.closed?
            'Movie '+r.video.opened+' · '+format(r.video.decoded)+' decoded frames in total':
            'Escape to skip · Enter to select · Arrow keys to drive';
    }
    out('scenes').textContent=format(displayed);
    if(r.trace?.length)out('trace').textContent=r.trace.slice(-6).map(([fn,ret])=>'0x'+ret+'   '+fn).join('\n');
    out('wasm').textContent=r.wasmMs.toFixed(1)+' ms';
    out('api').textContent=r.apiMs.toFixed(1)+' ms';
}
function stop(text){
    out('state').textContent='Stopped';
    out('detail').textContent=text;
    out('flag').classList.add('stopped');
}
if(!crossOriginIsolated)throw Error('Isolation headers required');
const worker=new Worker('/runtime/worker.mjs'+location.search,{type:'module'});
const element=out('screen');
const direct=new URL(location.href).searchParams.has('direct');
const canvas=direct?element.transferControlToOffscreen():{width:element.width,height:element.height};
const output=direct?null:element.getContext('2d',{alpha:false});
worker.postMessage({kind:'start',canvas,direct},direct?[canvas]:[]);
controls(worker);
worker.onerror=e=>{const error=e.message||'Worker could not load. Check server logs.';stop(error);window.dsf={error}};
worker.onmessage=({data})=>{
    if(data.pixels){
        output.putImageData(new ImageData(new Uint8ClampedArray(data.pixels),canvas.width,canvas.height),0,0);
        if(data.scene){
            displayed++;
            // Sample completed Canvas2D uploads. Motion checks and explicit
            // driving windows are still needed for a gameplay benchmark.
            const words=new Uint32Array(data.pixels);
            let hash=0;
            for(let i=0;i<words.length;i+=509)hash=Math.imul(hash^words[i],16777619);
            samples.push([performance.now(),hash>>>0,window.progress?.blocks]);
            if(samples.length>24000)samples.splice(0,4096);
        }
        worker.postMessage({kind:'recycle',pixels:data.pixels},[data.pixels]);return;
    }
    if(data.stage)out('detail').textContent=data.stage;
    if(data.progress){window.progress=data.progress;window.gpu=data.gpu;update(data.progress)}
    if(data.error){stop(data.error);window.dsf=data;return}
    if(!data.result)return;
    const r=window.dsf=data.result;
    update(r);
    stop(r.reason+(r.opcode?' · '+r.opcode:''));
    out('source').textContent='Driver.exe  /  SHA-256  '+r.hash.slice(0,16)+'…';
    out('network').textContent=(r.io.networkBytes/1048576).toFixed(2)+' MiB';
    out('cache').textContent=format(r.io.opfs)+' blocks';
    out('trace').textContent=r.trace.slice(-6).map(([fn,ret])=>'0x'+ret+'   '+fn).join('\n');
};
out('audio').onclick=async()=>{
    const button=out('audio');button.disabled=true;
    try{
        const context=new AudioContext({sampleRate:48000});
        await context.resume();
        await context.audioWorklet.addModule('/runtime/pcm.mjs');
        const node=new AudioWorkletNode(context,'driver-pcm',{numberOfInputs:0,outputChannelCount:[2]});
        node.connect(context.destination);
        const channel=new MessageChannel();
        channel.port1.onmessage=({data})=>node.port.postMessage(data);
        worker.postMessage({kind:'audio',port:channel.port2},[channel.port2]);
        button.textContent='Mute audio';
        button.onclick=async()=>{
            if(context.state==='running')await context.suspend();else await context.resume();
            button.textContent=context.state==='running'?'Mute audio':'Enable audio';
        };
    }catch(e){button.textContent='Audio unavailable';console.error(e)}
    button.disabled=false;
};
