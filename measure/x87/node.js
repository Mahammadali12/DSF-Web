const fs=require('fs');
const {exports:e}=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(process.argv[2])));
const mem=new DataView(e.memory.buffer);
function hex(value,width){return value.toString(16).padStart(width,'0')}
let results=[];
for(const line of fs.readFileSync(0,'utf8').trim().split('\n')){
    const [id,a,b,n]=line.split(' ').map((s,i)=>i===1||i===2?BigInt('0x'+s):Number(s));
    if(n>1){
        const start=process.hrtime.bigint();
        e.run(id,a,b,n);
        results.push(String(process.hrtime.bigint()-start));
    }else{
        const p=e.run(id,a,b,n);
        const row=[hex(mem.getBigUint64(p,true),16)];
        for(let i=0;i<5;i++)row.push(hex(mem.getUint16(p+8+2*i,true),4));
        results.push(row.join(' '));
    }
}
console.log(results.join('\n'));
