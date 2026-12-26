import {lowerModelDetail} from './detail.mjs';
import {createRenderer} from './gpu.mjs';
import {createProcess} from './process.mjs';
import {openAssets,download,CHUNK} from './assets.mjs';
const stage=name=>postMessage({stage:name});
let cpu,port,gpu;
self.onmessage=({data})=>{
    if(data.kind==='start'){
        main(data.canvas).catch(e=>postMessage({error:String(e),stack:e.stack}));return;
    }
    if(data.kind==='recycle'){gpu.recycle(data.pixels);return}
    if(data.kind==="audio"){port=data.port;cpu?.sound.attach(m=>port.postMessage(m))}
    else cpu?.input.input(data);
};
async function main(canvas){
    const start=performance.now();
    stage('Compiling WebAssembly');
    const [assets,layout,targets,module]=await Promise.all([
        openAssets(),download('/build/layout.json','json'),download('/build/dispatch.bin'),
        WebAssembly.compileStreaming(fetch('/build/driver.wasm'))]);
    stage('Reading Driver.exe');
    const file=await assets.read('Driver.exe',0,assets.stat('Driver.exe').size);
    cpu=await createProcess(module,layout,new Uint32Array(targets),file,assets,()=>download('/build/video-decoder.wasm'),download);
    if(port)cpu.sound.attach(m=>port.postMessage(m));
    gpu=await createRenderer(canvas,cpu);
    cpu.video.attach(cpu.d3d9.video);
    cpu.d3d9.attach(gpu);
    const startupMs=performance.now()-start;
    stage('Executing PE entry point');
    let report;
    const options=new URL(location.href).searchParams;
    const testing=options.has('test'),compact=options.has('lowDetail');
    // Let input and GPU callbacks run between slices without the nested
    // setTimeout minimum delay on every guest quantum.
    const turn=new MessageChannel();
    const yieldTurn=()=>new Promise(r=>{turn.port1.onmessage=r;turn.port2.postMessage(0)});
    let last=0;
    while(true){
        report=await cpu.execute(200000);
        if(report.reason!=='Budget')break;
        if(testing&&report.video.decoded>=36&&gpu.stats.moviePresents>=24){report.reason='Test checkpoint';break}
        const now=performance.now();
        if(now-last>=100){
            if(compact&&lowerModelDetail(cpu,gpu.stats))gpu.stats.lowDetail=true;
            postMessage({progress:report,gpu:gpu.stats});
            last=now;
        }
        if(gpu.stats.error)throw Error(gpu.stats.error);
        await yieldTurn();
    }
    await gpu.done();
    if(report.reason==='Unsupported instruction')
        report.opcode=(await download('/build/missing.json','json'))[report.pc]?.[0];
    const result={...report,gpu:gpu.stats,startupMs,io:{...assets.stats},compiled:targets.byteLength/4,hash:layout.hash,
        isolated:crossOriginIsolated,depth:cpu.e.depth.value};
    if(new URL(location.href).searchParams.has('test')){
        const name='Install/san_francisco.dngc',start=assets.stat(name).size-CHUNK-13;
        const a=await Promise.all([assets.read(name,start,32),assets.read(name,start,32)]);
        const b=await assets.read(name,start,32);
        result.probe={start,name,copies:[...a,b].map(x=>Array.from(x)),io:{...assets.stats}};
    }
    postMessage({result});
}
