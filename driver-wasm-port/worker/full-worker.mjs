import {planarDecoder} from './planar-decoder.mjs';
import {createProcess} from '../runtime/process.mjs';
import {openAssets,download} from '../runtime/assets.mjs';

let cpu;
async function boot(options){
    if(!crossOriginIsolated)throw Error('The server must set COOP and COEP');
    if(options.dispatch||options.baseline)throw Error('Incompatible engine selection');
    const [assets,layout,bytes]=await Promise.all([
        openAssets(),download('/build/x86/full.json','json'),download('/build/x86/full.wasm')
    ]);
    const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
    if(Array.from(digest,v=>v.toString(16).padStart(2,'0')).join('')!==layout.whole)
        throw Error('Full module does not match manifest');
    const module=await WebAssembly.compile(bytes);
    if(options.benchmark)await (await import('/tests/free-drive.mjs')).freeDrive(assets);
    const file=await assets.read('Driver.exe',0,assets.stat('Driver.exe').size);
    cpu=await createProcess(module,layout,[],file,assets,{planar:()=>planarDecoder(options.port)},
        undefined,!!options.breakdown,!!options.fixed);
    if(options.audit){
        // Distinguish package metadata reads at startup from bank streaming
        // during gameplay. Count completed reads without retaining audio.
        const bank=assets.stat('media/WWiseDefault.pck');
        const read=assets.read;
        const stats=cpu.sound.stats.package={reads:0,bytes:0,highestEnd:0};
        if(bank)assets.read=async(path,at,...args)=>{
            const data=await read(path,at,...args);
            if(assets.stat(path)===bank){
                stats.reads++;
                stats.bytes+=data.byteLength;
                stats.highestEnd=Math.max(stats.highestEnd,at+data.byteLength);
            }
            return data;
        };
    }
    const {e}=cpu;
    const sp=e.esp.value;
    const result=await cpu.execute(1);
    const dest=layout.entry+5+new DataView(cpu.byte.buffer).getInt32(layout.entry+1,true);
    if(cpu.byte[layout.entry]!==0xe8||result.blocks!==1||
       result.reason!=='Budget'||Number(result.pc)!==dest||e.esp.value!==sp-4||
       cpu.word[(sp-4)>>>2]!==layout.entry+5)throw Error('PE entry check failed '+JSON.stringify(result));
    postMessage({event:'entry',tuned:false,engine:'whole',sha256:layout.whole,isolated:crossOriginIsolated,shared:e.memory.buffer instanceof SharedArrayBuffer,
        entry:layout.entry.toString(16),pc:result.pc,returnAddress:cpu.word[(sp-4)>>>2].toString(16),
        entryBlocks:result.blocks,workUnit:'page entries'});
    if(options.entryOnly){
        const r=await cpu.execute(100000);
        postMessage({event:'startup',pc:r.pc,reason:r.reason,blocks:r.blocks,
            apiCalls:r.apiCalls,trace:r.trace});
        return;
    }
    const {play}=await import('./play-native.mjs');
    await play(cpu,null,options);
}
onmessage=({data})=>{
    if(data.kind==='start')boot(data).catch(e=>postMessage({event:'error',message:String(e),stack:e.stack}));
    else if(data.kind==='phase1')cpu.startTrace=data.frame;
    else cpu?.input.input(data);
};
