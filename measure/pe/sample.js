const fs = require('node:fs');
const d = '.bench/pe/';
const control = require('../../'+d+'prof/sample.node');
const memory = new WebAssembly.Memory({initial:512,maximum:512,shared:true});
const modulePE = new WebAssembly.Module(fs.readFileSync(d+'prof/debug.wasm'));
const e = new WebAssembly.Instance(modulePE,{env:{memory,mark:control}}).exports;
e.__stack_pointer.value=28<<20;
new Uint8Array(memory.buffer).set(fs.readFileSync(d+'memory.bin'),Number(fs.readFileSync(d+'base')));
function trial(){return e.run(0,+process.argv[2],128,1234)>>>0;}
const ref=trial();
control(2);
for(let i=0;i<+process.argv[3];i++)if(trial()!==ref)throw Error('unstable');
control(3);
console.error(ref.toString(16));
