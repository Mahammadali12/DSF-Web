import assert from 'node:assert/strict';
import {writeFileSync,openSync,readSync,closeSync} from 'node:fs';
import {setTimeout as wait} from 'node:timers/promises';
import {origin,socket,call,evaluate} from './cdp.mjs';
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
    for(const r of [first,warm]){
        console.log('video',r.video.decoded,'gpu',r.gpu);
        assert(r.scheduler.switches>0&&r.video.decoded>=36);
        assert(!r.gpu.error&&r.gpu.completed===r.gpu.submissions);
        assert(r.gpu.uploaded>20*1024*1024&&r.gpu.delivered>0);
        const range=await evaluate(`(()=>{
            const c=document.getElementById('screen');
            const a=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
            let hi=0,lo=255;
            for(let i=0;i<a.length;i+=16){hi=Math.max(hi,a[i]);lo=Math.min(lo,a[i])}
            return hi-lo;
        })()`);
        assert(range>20,'No visible video pixels');
        assert(r.gpu.moviePresents>=24&&r.gpu.indexed>=r.gpu.moviePresents&&r.gpu.programs>=3);
    }
    assert(warm.io.opfs>=49);
    const adapter=await evaluate('(async()=>{const a=await navigator.gpu?.requestAdapter();return a&&[a.info.vendor,a.info.architecture]})()');
    console.log('WebGPU',adapter);
    writeFileSync('build/browser.json',JSON.stringify({first,warm,adapter},null,2));
    const shot=await call('Page.captureScreenshot');
    writeFileSync('build/boot.png',Buffer.from(shot.data,'base64'));
    for(const path of ['/asset/0','/server.py','/build/cases.json','/Driver.exe'])
        assert(!(await fetch(origin+path)).ok);
}finally{socket.close()}
