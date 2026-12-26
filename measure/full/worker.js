(async()=>{
    const t0=performance.now();
    const bytes=await (await fetch('probe.wasm')).arrayBuffer();
    const start=performance.now();
    const m=await WebAssembly.compile(bytes);
    const ready=performance.now(),traps=[];
    const {exports:e}=await WebAssembly.instantiate(m,{env:{fault:(src,target,reason)=>{
        traps.push([src>>>0,target>>>0,reason]);
        console.error('guest trap',src.toString(16),target.toString(16),reason);
    }}});
    const loaded=performance.now();
    const unwind=e.unwind_test(),probe=e.probe();
    const after=performance.now();
    if(unwind!==321||probe!==1||!crossOriginIsolated||!(e.memory.buffer instanceof SharedArrayBuffer))
        throw Error('positive checks');
    for(let i=0;i<4;i++){
        let ok=false;
        try{e.negative(i)}catch(err){ok=err instanceof WebAssembly.RuntimeError}
        if(!ok||traps.length!==i+1||traps[i][2]!==[1,1,2,3][i])throw Error('trap '+i);
    }
    await fetch('result',{method:'POST',body:JSON.stringify({
        bytes:bytes.byteLength,isolated:crossOriginIsolated,shared:e.memory.buffer.byteLength,
        fetch_ms:start-t0,compile_ms:ready-start,instantiate_ms:loaded-ready,
        startup_ms:after-t0,unwind,probe,traps
    })});
})().catch(e=>fetch('error',{method:'POST',body:String(e)}));
