import {planarDecoder} from './planar-decoder.mjs';
// Both code generators run offline. Only typed Wasm functions execute guest blocks.
import {createProcess} from '../runtime/process.mjs';
import {openAssets,download} from '../runtime/assets.mjs';

const compile=name=>WebAssembly.compileStreaming(fetch('/build/'+name+'.wasm'));
let cpu;
async function boot(options){
    if(!crossOriginIsolated)throw Error('The server must set COOP and COEP');
    const [assets,layout,targets,module,regions,link,manifest]=await Promise.all([
        openAssets(),download('/build/x86/layout.json','json'),download('/build/dispatch.bin'),
        compile(options.dispatch?'x86/counted':options.baseline?'driver':'x86/tuned'),compile('x86/regions'),compile('x86/link'),download('/build/x86/regions.json','json')
    ]);
    if(options.benchmark)await (await import('/tests/free-drive.mjs')).freeDrive(assets);
    const file=await assets.read('Driver.exe',0,assets.stat('Driver.exe').size);
    const addresses=new Uint32Array(targets);
    if(layout.hash!==manifest.sha256||addresses.length!==manifest.staticBlocks)
        throw Error('Rebuild the C regions for this dispatch table');
    for(const [pc,index] of Object.entries(manifest.slots))
        if(addresses[index-1]!==Number(pc))throw Error('Wrong block index for '+pc);
    const loadCold=path=>{
        const index=path.match(/cold-(\d+)\.wasm$/);
        const extra=path.endsWith('cold.bin')||index&&Number(index[1])>=layout.cold.firstExtra;
        return download(extra?path.replace('/build/','/build/x86/'):path);
    };
    cpu=await createProcess(module,layout,addresses,file,assets,{planar:()=>planarDecoder(options.port)},loadCold,!!options.breakdown,!!options.fixed);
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
    if(options.dispatch){
        const cold=new Uint32Array(await loadCold('/build/cold.bin'));
        const base=layout.limit+4*(layout.hi-layout.lo);
        const counts=new Uint32Array(e.memory.buffer,base,1+addresses.length+cold.length);
        if(base+counts.byteLength>layout.pageMap-(1<<20))throw Error('Dispatcher counters overlap access map');
        cpu.counts=counts;
        cpu.entryCounts=()=>{
            let total=0;
            const rows=[];
            for(let i=1;i<counts.length;i++){
                if(!counts[i])continue;
                total+=counts[i];
                const pc=i<=addresses.length?addresses[i-1]:cold[i-addresses.length-1];
                rows.push([pc.toString(16),counts[i]]);
            }
            rows.sort((a,b)=>b[1]-a[1]);
            if(!total)throw Error('No counted dispatches');
            return {total,distinct:rows.length,top:rows.slice(0,512)};
        };
    }
    const c=new WebAssembly.Instance(regions,{env:{memory:e.memory}}).exports;
    if(addresses[manifest.shaderSlot-1]!==0xbc6ef0||addresses[manifest.uploadSlot-1]!==0xbc6ff0)throw Error('Wrong shader lookup slot');
    const original={shader:e.blocks.get(manifest.shaderSlot),upload:e.blocks.get(manifest.uploadSlot)};
    if(manifest.clearSlot){
        if(addresses[manifest.clearSlot-1]!==0x40a480)throw Error('Wrong vector slot');
        original.clear=e.blocks.get(manifest.clearSlot);
    }
    const hooks=new WebAssembly.Instance(link,{cpu:e,c,original}).exports;
    if(!options.baseline)cpu.setRunner(hooks.run);
    else{
        e.blocks.set(manifest.shaderSlot,original.shader);
        e.blocks.set(manifest.uploadSlot,original.upload);
        if(original.clear)e.blocks.set(manifest.clearSlot,original.clear);
    }
    const sp=e.esp.value;
    const result=await cpu.execute(1);
    const dest=layout.entry+5+new DataView(cpu.byte.buffer).getInt32(layout.entry+1,true);
    if(cpu.byte[layout.entry]!==0xe8||hooks.entered.value!==layout.entry||
       result.reason!=='Budget'||Number(result.pc)!==dest||e.esp.value!==sp-4||
       cpu.word[(sp-4)>>>2]!==layout.entry+5)throw Error('PE entry check failed '+JSON.stringify(result));
    postMessage({event:'entry',tuned:!options.baseline,isolated:crossOriginIsolated,shared:e.memory.buffer instanceof SharedArrayBuffer,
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
    else if(data.kind==='count'&&cpu?.counts)cpu.startCount=true;
    else if(data.kind==='phase1')cpu.startTrace=data.frame;
    else cpu?.input.input(data);
};
