(async()=>{
    const ids=await (await fetch('ids')).json();
    const baseline=new Uint8Array(await (await fetch('expected')).arrayBuffer());
    const {instance:{exports:e}}=await WebAssembly.instantiate(await (await fetch('diag.wasm')).arrayBuffer(),
        {env:{fault:(a,b,c)=>{throw Error([a,b,c])}}});
    const size=e.footprint(), rounds=15, modes=9;
    const data={};
    for(const [key,id] of Object.entries(ids)){
        data[key]=[];
        for(let round=-1;round<rounds;round++){
            const row=[];
            for(let j=0;j<modes;j++){
                const mode=(j*(round%2?8:1)+round+1)%modes;
                const run=mode===7?e.direct_run:e.run;
                e.activate(mode===7?6:mode);
                const ptr=mode===7?e.direct_prepare():e.prepare();
                run(id,256);
                const got=new Uint8Array(e.memory.buffer,ptr,size);
                for(let b=0;b<size;b++)if(got[b]!==baseline[(id+1)*size+b])throw Error([key,mode,b]);
                run(id,round<0?524288:65536);
                const start=performance.now();
                run(id,1048576);
                row[mode]=Math.round((performance.now()-start)*1e6);
            }
            if(round>=0)data[key].push(row);
        }
    }
    await fetch('done',{method:'POST',body:JSON.stringify(data)});
})().catch(err=>fetch('error',{method:'POST',body:String(err)}));
