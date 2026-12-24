import assert from 'node:assert/strict';
import {writeFileSync,openSync,readSync,closeSync} from 'node:fs';
import {setTimeout as wait} from 'node:timers/promises';
const origin='http://127.0.0.1:5192';
const pages=await (await fetch('http://127.0.0.1:9232/json/list')).json();
const page=pages.find(p=>p.type==='page'&&p.url.startsWith(origin+'/'));
assert(page,'Launch the isolated local Chrome test profile on port 9232');
const socket=new WebSocket(page.webSocketDebuggerUrl);
const pending=new Map();
let id=0;
socket.onmessage=({data})=>{
    const m=JSON.parse(data),job=pending.get(m.id);
    if(job){pending.delete(m.id);if(m.error)job.reject(Error(m.error.message));else job.resolve(m.result)}
};
await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject});
function call(method,params={}){
    return new Promise((resolve,reject)=>{
        pending.set(++id,{resolve,reject});
        socket.send(JSON.stringify({id,method,params}));
    });
}
async function evaluate(expression){
    const {result,exceptionDetails}=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
    if(exceptionDetails)throw Error(exceptionDetails.text);
    return result.value;
}
async function run(){
    const url=origin+'/?test='+Date.now();
    await call('Page.navigate',{url});
    for(let i=0;i<600;i++){
        await wait(100);
        const r=await evaluate('location.href==='+JSON.stringify(url)+' && window.dsf');
        if(!r)continue;
        if(r.error)throw Error(r.error+' '+r.stack);
        assert(r.isolated);assert(r.blocks>110000);assert(r.apiCalls>=900);
        const {start,name,copies,io}=r.probe;
        assert.equal(name,'Install/san_francisco.dngc');
        const fd=openSync('../'+name,'r'),b=Buffer.alloc(32);
        try{assert.equal(readSync(fd,b,0,32,start),32)}finally{closeSync(fd)}
        for(const bytes of copies)assert.deepEqual(bytes,[...b]);
        assert(io.merged>=1&&io.memory>=1);
        console.log(r.pc,r.reason,r.opcode||'',r.blocks,'blocks',r.apiCalls,'calls',r.io);
        return r;
    }
    throw Error('Browser did not finish startup');
}
try{
    const first=await run(),warm=await run();
    assert.equal(warm.reason,'Test checkpoint');assert.equal(first.reason,warm.reason);
    assert(warm.scheduler.switches>0&&warm.video.decoded>=12&&warm.gpu.completed>0&&!warm.gpu.error);
    assert(warm.io.opfs>=49);
    const adapter=await evaluate('(async()=>{const a=await navigator.gpu?.requestAdapter();return a&&[a.info.vendor,a.info.architecture]})()');
    console.log('WebGPU',adapter);
    writeFileSync('build/browser.json',JSON.stringify({first,warm,adapter},null,2));
    const shot=await call('Page.captureScreenshot');
    writeFileSync('build/boot.png',Buffer.from(shot.data,'base64'));
    for(const path of ['/asset/0','/server.py','/build/cases.json','/Driver.exe'])
        assert(!(await fetch(origin+path)).ok);
}finally{socket.close()}
