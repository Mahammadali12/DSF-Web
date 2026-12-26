// Development-only link step. Only tools/lift.py generates modules.
// Rebuild with make build afterwards to verify a fully standalone image.
import {boot} from './host.mjs';
import {createInterface} from 'node:readline';
import {appendFileSync,writeFileSync,readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const c=await boot(),{e,layout,word}=c;
if(process.env.DSF_PROFILE==='1')(await import('./profile.mjs')).profile(c);
const reader=createInterface({input:process.stdin,terminal:false});
const lines=reader[Symbol.asyncIterator]();
const observed=new Set(readFileSync('tools/observed.txt','utf8').trim().split('\n'));
// Feed physical key transitions through the same input path as the page.
const drive=process.env.DSF_INPUT==='1';
const budget=Number(process.env.DSF_BUDGET||1800000000);
const throttle=process.env.DSF_DRIVE==='1';
const warmup=1250000000;
let windowStart,windowFrames;

let count=0,transition=0,next=50000000,keyDown=false,driveKey=false;
async function run(){
    while(true){
        const limit=drive?Math.min(next,budget):budget;
        const result=await c.execute(Math.max(0,limit-count));
        count=result.blocks+result.apiCalls;
        if(result.reason!=='Budget'||limit>=budget)return result;
        if(throttle&&transition>=20){
            if(!windowStart){
                c.input.input({kind:'key',scan:200,vk:38,down:true});
                windowStart=performance.now();windowFrames=result.graphics.presents;
            }
            console.error('throttle',count,result.graphics.presents-windowFrames,'guest presents',
                Math.round(performance.now()-windowStart),'ms',result.graphics.draws,'draw calls');
            next=count+100000000;continue;
        }
        if(!throttle&&drive&&transition>=16){
            // Movie 2 can still be playing when the initial menu presses
            // end on a slow run. Do not start driving in that loop.
            const menu=result.video.opened===2&&result.video.closed<2;
            const active=menu||(result.video.opened>=3&&result.video.closed<result.video.opened);
            if(keyDown&&!active){
                c.input.input({kind:'key',scan:28,vk:13,down:false});keyDown=false;
                console.error('release',count);next=count+20000000;continue;
            }
            if(active){
                const down=!keyDown;
                c.input.input({kind:'key',scan:28,vk:13,down});keyDown=down;
                console.error('skip',down,count,result.video.decoded);
                next=count+(down?4000000:menu?65000000:20000000);continue;
            }
            if(!driveKey&&result.video.closed>=3&&count>=1250000000){
                c.input.input({kind:'key',scan:200,vk:38,down:true});driveKey=true;
                console.error('drive',count);
            }
            next=count+50000000;continue;
        }
        const skip=transition<2;
        const down=transition%2===0;
        c.input.input({kind:'key',scan:skip?1:28,vk:skip?27:13,down});
        console.error('key',skip?'Escape':'Enter',down,count,result.video.decoded);
        ++transition;
        next=throttle&&transition===16?1100000000:throttle&&transition===20?warmup:count+(down?4000000:65000000);
    }
}
for(let iteration=0;iteration<2048;iteration++){
    const result=await run();
    writeFileSync('build/frontier.json',JSON.stringify(result,null,2));
    console.log(JSON.stringify(result));
    if(result.reason!=='Untranslated target')break;
    const line=await lines.next();
    if(line.done)break;
    const {addresses,offset,code}=JSON.parse(line.value);
    assert.equal(+result.pc,addresses[0]);
    assert.equal(e.blocks.grow(addresses.length),offset);
    new WebAssembly.Instance(new WebAssembly.Module(Buffer.from(code,'base64')),{cpu:e,math:Math});
    addresses.forEach((pc,i)=>{
        assert(pc>=layout.lo&&pc<layout.hi);
        const slot=layout.limit/4+pc-layout.lo;
        assert.equal(word[slot],0);
        word[slot]=offset+i;
    });
    if(!observed.has(addresses[0].toString(16)))appendFileSync('tools/observed.txt',addresses[0].toString(16)+'\n');
    count=result.blocks+result.apiCalls;
}
reader.close();
