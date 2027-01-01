import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const builds=['reference','hybrid'].map(name=>{
    const code=readFileSync(process.argv[2]+'/'+name+'.wasm');
    return new WebAssembly.Instance(new WebAssembly.Module(code)).exports;
});
const count=65536;
function check(op,cw,seed){
    const [a,b]=builds.map(m=>new Uint8Array(m.memory.buffer,m.exercise(op,cw,seed),16*count));
    const i=a.findIndex((v,j)=>v!==b[j]);
    assert.equal(i,-1,`op=${op} cw=${cw} seed=${seed} record=${i>>4}`);
}
for(const op of [0,1]){
    const name=op?'quotient87':'root87';
    for(const pc of [0,2,3])for(let rc=0;rc<4;rc++)
        check(op,0x7f|(pc<<8)|(rc<<10),0xabc123+rc+pc*4);
    console.log(name,12*count,'full records identical');
    const times=[[],[]];
    for(let i=0;i<16;i++){
        for(const id of i%2?[1,0]:[0,1]){
            const start=process.hrtime.bigint();
            builds[id].exercise(op,0x37f,42+i);
            const elapsed=Number(process.hrtime.bigint()-start);
            if(i>=4)times[id].push(elapsed/count);
        }
    }
    const med=times.map(values=>{
        values.sort((a,b)=>a-b);
        return (values[5]+values[6])/2;
    });
    console.log(name,'12 rounds median ns per record, reference and hybrid',...med,'ratio',med[0]/med[1]);
}
