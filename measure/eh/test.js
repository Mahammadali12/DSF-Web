const fs=require('node:fs');
const hex=n=>(n>>>0).toString(16).padStart(8,'0');
const moduleBytes=fs.readFileSync('.bench/eh/wasm');
const {exports:e}=new WebAssembly.Instance(new WebAssembly.Module(moduleBytes),{env:{
    trace:(ev,pc,sp,frame)=>console.log(String(ev).padStart(2,'0'),hex(pc),'esp='+hex(sp),'fs0='+hex(frame)),
    fault:(src,dst,why)=>console.error('trap source='+hex(src),'target='+hex(dst),'reason='+why)
}});
new Uint8Array(e.memory.buffer).set(fs.readFileSync('.bench/eh/image'),e.image_base());
if(e.verify()!==1)throw Error('unwind');
