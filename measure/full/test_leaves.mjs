// Compare two linked game modules at their public execution boundary.
// No server, browser profile, game saves or native guest are needed.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync as read} from 'node:fs';
const digest=bytes=>createHash('sha256').update(bytes).digest('hex');
const guest=read('Driver.exe');
const sp=0x1fff00,exit=0x48000040,data=0x200003;
function load(dir){
    const layout=JSON.parse(read(dir+'/full.json')),bytes=read(dir+'/full.wasm');
    assert.equal(digest(guest),layout.hash);
    assert.equal(digest(bytes),layout.whole);
    const e=new WebAssembly.Instance(new WebAssembly.Module(bytes),{env:{
        fault(src,dst,kind){throw Error([src,dst,kind].join(' '))}
    }}).exports;
    const mem=Buffer.from(e.memory.buffer);
    for(const s of layout.sections)
        guest.copy(mem,s.start,s.offset,s.offset+s.fileSize);
    return {e,mem,hash:layout.whole};
}
const modules=[process.argv[2],'driver-wasm-port/build/x86'].map(load);
assert.notEqual(modules[0].hash,modules[1].hash);
let state=1234567;
function random(){
    state^=state<<13;state^=state>>>17;state^=state<<5;
    return state>>>0;
}
const input=Buffer.alloc(128);
function invoke({e,mem},pc,i){
    e.reset(0x300000,sp);
    input.copy(mem,data);
    mem.fill(0x39,sp-64,sp+32);
    for(let j=0;j<8;j++)if(j!==4)mem.writeUInt32LE(input.readUInt32LE(j*4),e.reg(j));
    const out=[data+64,data,data+4,data+16][i%4];
    const args=pc===0x40b110?[input.readUInt32LE(0)]:
        pc===0x4085d0?[out,data,data+16,data+32]:[out,data];
    [exit,...args].forEach((x,j)=>mem.writeUInt32LE(x,sp+j*4));
    assert.equal(e.run(pc,64),exit);
    return Buffer.concat([mem.subarray(e.context(),e.context()+e.size()),
        mem.subarray(data,data+128),mem.subarray(sp-64,sp+32)]);
}
for(const pc of [0x4085d0,0x40b110,0x40b1c0]){
    for(let i=0;i<8192;i++){
        for(let j=0;j<input.length;j+=4)input.writeUInt32LE(random(),j);
        if(pc===0x40b110&&i%3)input.writeFloatLE((random()/2**32-.5)*100,0);
        if(pc===0x40b1c0&&i%3)for(let j=0;j<4;j++)
            input.writeUInt32LE(0x800000+random()%0x7f000000,j*4);
        if(pc===0x40b1c0&&i%8<2){
            const special=[0,0x80000000,1,0x7fffff,0xbf800000,0x7f800000,0x7fa00001,0xffc01234];
            for(let j=0;j<4;j++)input.writeUInt32LE(special[((i>>3)+j)%8],j*4);
        }
        const [a,b]=modules.map(m=>invoke(m,pc,i));
        if(!a.equals(b)){
            const j=a.findIndex((v,j)=>v!==b[j]);
            throw Error(`pc=${pc.toString(16)} case=${i} byte=${j} old=${a[j]} new=${b[j]} input=${input.subarray(0,16).toString('hex')}`);
        }
    }
    console.log(pc.toString(16),8192,'context, scratch and data matches');
}

// Alternating microbenchmarks include the same reset and Wasm boundary
// costs in both builds. The full driving test remains the decision metric.
if(process.argv.includes('--time')){
    const count=131072;
    for(const pc of [0x4085d0,0x40b110,0x40b1c0]){
        const times=[[],[]];
        for(let round=-4;round<12;round++){
            let previous;
            for(const id of (round&1)?[1,0]:[0,1]){
                const {e,mem}=modules[id],words=new Uint32Array(mem.buffer);
                for(let j=0;j<12;j++)mem.writeFloatLE((j+1)*(round+10)/64,data+j*4);
                [exit,data+64,pc===0x4085d0?data+32:data,data,data+16]
                    .forEach((v,j)=>words[(sp>>>2)+j]=v);
                let hash=0;
                const start=process.hrtime.bigint();
                for(let i=0;i<count;i++){
                    e.reset(0x300000,sp);
                    if(pc===0x40b110)words[(sp>>>2)+1]=0x3e800000+(i*1033&0xffffff);
                    hash^=e.run(pc,64);
                    hash+=pc===0x40b110?words[(sp>>>2)+1]:mem.readUInt32LE(data+64);
                }
                const elapsed=Number(process.hrtime.bigint()-start)/count;
                if(previous!==undefined)assert.equal(hash,previous);
                previous=hash;
                if(round>=0)times[id].push(elapsed);
            }
        }
        const med=times.map(x=>{x.sort((a,b)=>a-b);return (x[5]+x[6])/2});
        console.log(pc.toString(16),'median ns/call including reset',...med,'ratio',med[0]/med[1]);
    }
}
