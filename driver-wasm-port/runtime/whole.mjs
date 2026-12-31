// Bridge the scheduler's register interface to the full recompile. Each
// suspended thread keeps the entire C context, including lazy x87 state.
export function bindWhole(module){
    function fault(src,dst,reason){
        const hex=n=>'0x'+(n>>>0).toString(16);
        throw Error('Full translation fault '+reason+' from '+hex(src)+' to '+hex(dst));
    }
    const w=new WebAssembly.Instance(module,{env:{fault}}).exports;
    const word=new Uint32Array(w.memory.buffer);
    const context=new Uint8Array(w.memory.buffer,w.context(),w.size());
    w.reset(0,0);
    const e={memory:w.memory,run:w.run,fault:{value:0},bad:{value:0},
        saveThread(t){
            t.saved.eax=e.eax.value;
            t.context??=new Uint8Array(context.length);
            t.context.set(context);
        },
        restoreThread(t){
            if(t.context)context.set(t.context);
            else w.reset(t.teb,t.saved.esp);
            // The scheduler can complete a wait while this thread is parked.
            e.eax.value=t.saved.eax??0;
        }};
    for(const [i,key] of ['eax','ecx','edx','ebx','esp','ebp','esi','edi','fs','ip','steps'].entries()){
        const pos=w.reg(i)>>>2;
        e[key]={get value(){return word[pos]},set value(v){word[pos]=v}};
    }
    return e;
}
