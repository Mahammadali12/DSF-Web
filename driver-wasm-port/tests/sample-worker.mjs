// Run on the disposable local CDP page while driving, outside pacing tests.
// Use a separate connection so profiler events don't enter the navigation log.
import {socket,call,origin} from './cdp.mjs';
import {existsSync,writeFileSync} from 'node:fs';
import {setTimeout as wait} from 'node:timers/promises';
let id=1000;
const pending=new Map();
let sessionId;
socket.addEventListener('message',({data})=>{
    const msg=JSON.parse(data);
    if(msg.method==='Target.attachedToTarget'&&msg.params.targetInfo.type==='worker'&&
        msg.params.targetInfo.url.startsWith(origin+(process.env.DSF_TEST_WORKER||'/runtime/worker.mjs')))sessionId=msg.params.sessionId;
    if(msg.sessionId!==sessionId||!pending.has(msg.id))return;
    const {resolve,reject}=pending.get(msg.id);
    pending.delete(msg.id);
    if(msg.error)reject(Error(msg.error.message));else resolve(msg.result);
});
function command(method,params={}){
    return new Promise((resolve,reject)=>{
        pending.set(++id,{resolve,reject});
        socket.send(JSON.stringify({id,method,params,sessionId}));
    });
}
try{
    await call('Target.setAutoAttach',{autoAttach:true,waitForDebuggerOnStart:false,flatten:true,
        filter:[{type:'worker',exclude:false},{exclude:true}]});
    for(let i=0;!sessionId&&i<20;i++)await wait(100);
    if(!sessionId)throw Error('No local game worker found');
    await command('Profiler.enable');
    await command('Profiler.setSamplingInterval',{interval:500});
    // Linux Chrome and hrtime use CLOCK_MONOTONIC. Check both ends of
    // the recording and report the offset to the worker's epoch stamps.
    const stamp=()=>({mono:Number(process.hrtime.bigint())/1e6,epoch:Date.now()});
    const start=stamp();
    await command('Profiler.start');
    const started=stamp();
    if(process.env.DSF_PROFILE_END){
        while(!existsSync(process.env.DSF_PROFILE_END)){
            if(stamp().mono-start.mono>900000)throw Error('Profiler timeout');
            await wait(100);
        }
    }else await wait(12000);
    const stop=stamp();
    const {profile}=await command('Profiler.stop');
    const stopped=stamp();
    if(process.env.DSF_PROFILE_END)profile.timestamps={start,started,stop,stopped};
    writeFileSync(process.env.DSF_TEST_PROFILE||'build/worker.cpuprofile',JSON.stringify(profile));
    const totals=new Map();
    for(const {callFrame:f,hitCount:h} of profile.nodes){
        const k=f.functionName||f.url;
        if(h)totals.set(k,(totals.get(k)||0)+h);
    }
    console.log(profile.samples.length,'samples',Array.from(totals).sort((a,b)=>b[1]-a[1]).slice(0,18));
}finally{socket.close()}
