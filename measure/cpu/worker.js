(async()=>{
    const {instance:{exports:e}}=await WebAssembly.instantiate(await (await fetch('bench.wasm')).arrayBuffer(),
        {env:{fault:(src,dst,why)=>{throw Error('guest trap '+[src>>>0,dst>>>0,why])}}});
    const {cases,rounds}=await (await fetch('options')).json();
    const bytes=e.footprint(),ptr=e.prepare();
    const snapshot=()=>new Uint8Array(e.memory.buffer,ptr,bytes).slice();
    const check=[snapshot()];
    for(let i=0;i<cases;i++){
        e.prepare();e.run(i,256);
        check.push(snapshot());
        e.run(i,1<<19);
    }
    await fetch('check',{method:'POST',body:new Blob(check)});
    const times=[];
    for(let k=0;k<rounds;k++){
        const row=[];
        for(let i=0;i<cases;i++){
            e.prepare();e.run(i,65536);
            const start=performance.now();
            e.run(i,1<<20);
            row.push(Math.round((performance.now()-start)*1e6));
        }
        times.push(row);
    }
    await fetch('done',{method:'POST',body:JSON.stringify(times)});
})().catch(err=>fetch('error',{method:'POST',body:String(err)}));
