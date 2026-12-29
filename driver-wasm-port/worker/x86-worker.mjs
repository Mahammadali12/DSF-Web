// Both code generators run offline. Only typed Wasm functions execute guest blocks.
import {createProcess} from '../runtime/process.mjs';
import {openAssets,download} from '../runtime/assets.mjs';

const compile=name=>WebAssembly.compileStreaming(fetch('/build/'+name+'.wasm'));
let cpu;
async function boot(options){
    if(!crossOriginIsolated)throw Error('The server must set COOP and COEP');
    const [assets,layout,targets,module,regions,link,manifest]=await Promise.all([
        openAssets(),download('/build/layout.json','json'),download('/build/dispatch.bin'),
        compile('driver'),compile('x86/regions'),compile('x86/link'),download('/build/x86/regions.json','json')
    ]);
    const file=await assets.read('Driver.exe',0,assets.stat('Driver.exe').size);
    const addresses=new Uint32Array(targets);
    if(layout.hash!==manifest.sha256||addresses.length!==manifest.staticBlocks)
        throw Error('Rebuild the C regions for this dispatch table');
    for(const [pc,index] of Object.entries(manifest.slots))
        if(addresses[index-1]!==Number(pc))throw Error('Wrong block index for '+pc);
    cpu=await createProcess(module,layout,addresses,file,assets,()=>download('/build/video-decoder.wasm'),download);
    const {e}=cpu;
    const c=new WebAssembly.Instance(regions,{env:{memory:e.memory}}).exports;
    const hooks=new WebAssembly.Instance(link,{cpu:e,c}).exports;
    const sp=e.esp.value;
    const result=await cpu.execute(1);
    const dest=layout.entry+5+new DataView(cpu.byte.buffer).getInt32(layout.entry+1,true);
    if(cpu.byte[layout.entry]!==0xe8||hooks.entered.value!==layout.entry||
       result.reason!=='Budget'||Number(result.pc)!==dest||e.esp.value!==sp-4||
       cpu.word[(sp-4)>>>2]!==layout.entry+5)throw Error('PE entry check failed '+JSON.stringify(result));
    postMessage({event:'entry',isolated:crossOriginIsolated,shared:e.memory.buffer instanceof SharedArrayBuffer,
        entry:layout.entry.toString(16),pc:result.pc,returnAddress:cpu.word[(sp-4)>>>2].toString(16),
        cCalls:hooks.calls.value,cBlocks:manifest.cBlocks,staticBlocks:addresses.length});
    if(options.entryOnly){
        const r=await cpu.execute(100000);
        postMessage({event:'startup',pc:r.pc,reason:r.reason,cCalls:hooks.calls.value,blocks:r.blocks,
            apiCalls:r.apiCalls,trace:r.trace});
        return;
    }
    const {play}=await import('./play-native.mjs');
    await play(cpu,hooks,options);
}
onmessage=({data})=>{
    if(data.kind==='start')boot(data).catch(e=>postMessage({event:'error',message:String(e),stack:e.stack}));
    else cpu?.input.input(data);
};
