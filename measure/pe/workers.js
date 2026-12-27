const { Worker, workerData, isMainThread, parentPort } = require('node:worker_threads');
const fs = require('node:fs');
const path = '.bench/pe/';
if (!isMainThread) {
    const { module, memory, lane, entry } = workerData;
    let begin, total, count;
    function mark(start){
        const now=process.hrtime.bigint();
        if(start) begin=now;
        else {total+=now-begin; count++;}
    }
    const e = new WebAssembly.Instance(module, { env: { memory, mark } }).exports;
    // Each instance has its own mutable globals and private downward stack.
    e.__stack_pointer.value = (28 + 2 * lane) << 20;
    parentPort.on('message', args => {
        total=0n;
        count=0;
        const value=e[entry](lane, ...args) >>> 0;
        if(workerData.profile){
            if(count!==args[1]) throw Error('missing timestamps');
            console.error('integrate',lane,...args,String(total));
        }
        parentPort.postMessage(value);
    });
    parentPort.postMessage('ready');
} else {
    main().catch(err => { console.error(err); process.exit(1); });
}
async function main() {
    const memory = new WebAssembly.Memory({initial:512, maximum:512, shared:true});
    const variant = process.argv[2] || 'lift';
    const module = new WebAssembly.Module(fs.readFileSync(path+variant+'.wasm'));
    const imports = WebAssembly.Module.imports(module);
    const profile=variant==='profile';
    if (imports.map(i=>i.name).sort().join(',')!==(profile?'mark,memory':'memory')) throw Error('unexpected import');
    const entry = ['single','double'].includes(variant)?'scene':'run';
    const bytes = new Uint8Array(memory.buffer);
    if (entry==='run') bytes.set(fs.readFileSync(path+'memory.bin'), Number(fs.readFileSync(path+'base')));
    const workers = [0,1].map(lane=>new Worker(__filename,{workerData:{module,memory,lane,entry,profile}}));
    function next(w) {
        return new Promise(resolve=>w.once('message',resolve));
    }
    for (const w of workers) w.on('error',err=>{throw err});
    await Promise.all(workers.map(next));
    for (const row of fs.readFileSync(0,'utf8').trim().split('\n')) {
        const [cw,n,s] = row.split(' ');
        const args = [parseInt(cw,16),Number(n),Number(s)];
        if (entry==='scene' && args[0] !== (variant==='single'?0x7f:0x27f)) throw Error('precision');
        const replies = workers.map(next);
        const start = process.hrtime.bigint();
        for (const w of workers) w.postMessage(args);
        const values = await Promise.all(replies);
        const elapsed = process.hrtime.bigint()-start;
        console.log(cw,n,s,...values.map(x=>x.toString(16).padStart(8,'0')),String(elapsed));
    }
    await Promise.all(workers.map(w=>w.terminate()));
}
