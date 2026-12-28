// CPU-only replay from a real WebGL initialization. No rendering timing here.
const fs=require('node:fs'),path=require('node:path');
const dir=path.resolve('.bench',process.env.BUILD||'lights2-prof');
const sample=require(dir+'/sample.node');
const file=fs.readFileSync(dir+'/snapshot.bin');
const mod=new WebAssembly.Module(fs.readFileSync(dir+'/web/fast.wasm'));
const imports={},seen={};
for(const {name,module} of WebAssembly.Module.imports(mod)){
    (imports[module]??={})[name]=(...args)=>{
        seen[name]=(seen[name]||0)+1;
        if(name==='emscripten_get_now')return performance.now();
        if(name==='config')return [768,17,0,120][args[0]];
        if(name==='glGetError')return 0;
        // Only accept output-only commands. No skipped guest-facing results.
        if(/^gl(Bind|Draw|Enable|Disable|Viewport|ActiveTexture|Uniform|UseProgram|BufferSubData|VertexAttribPointer|Clear|Blend)/.test(name))return;
        throw Error('missing runtime call '+name);
    }
}
let e=new WebAssembly.Instance(mod,imports).exports;
const m=new Uint8Array(e.memory.buffer);
m.set(file.subarray(0,33554432));
m.set(file.subarray(33554432,-16),e.state());
e.resume_guest(file.readUInt32LE(file.length-16));
function stats(){return [0,1,2].map(i=>e.calls(i));}
for(let i=0;i<12;i++)e.replay(i);
const before=stats();
// BenchLoop resets the host frame checker after warmup. Reinstantiate
// host globals with the post-warmup guest RAM and thread preserved.
const oldThread=e.state();
e=new WebAssembly.Instance(mod,imports).exports;
const renewed=new Uint8Array(e.memory.buffer);
renewed.set(m.subarray(0,33554432));
renewed.set(m.subarray(oldThread,oldThread+file.length-33554432-16),e.state());
e.resume_guest(file.readUInt32LE(file.length-16));
sample(2);
const t=performance.now();
for(let i=0;i<120;i++){
    sample(1); e.replay(i); sample(0);
}
const elapsed=performance.now()-t;
sample(3);
console.error('frames',120,'elapsed ms',elapsed,'mean',elapsed/120,'warmup',before,'all',stats());
console.error('imports',seen);
