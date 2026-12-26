// Drive the page via real keyboard events on a disposable CDP profile.
import {writeFileSync,appendFileSync} from 'node:fs';
import {setTimeout as wait} from 'node:timers/promises';
import {origin,socket,call,evaluate} from './cdp.mjs';
const url=origin+'/?navigation='+Date.now()+(process.env.DSF_LOW_DETAIL?'&lowDetail':'');
const vks={Escape:27,Enter:13,ArrowUp:38,ArrowDown:40,ArrowLeft:37,ArrowRight:39};
async function key(code,down){
    await call('Input.dispatchKeyEvent',{type:down?'keyDown':'keyUp',code,key:code,windowsVirtualKeyCode:vks[code]});
}
try{
    await call('Emulation.setDeviceMetricsOverride',{width:1200,height:1000,deviceScaleFactor:1,mobile:false});
    await call('Page.navigate',{url});
    let next=50000000,index=0,capture=0,cinematic=0,driving=false;
    const steer=process.env.DSF_STEER?[
        [3000000000,'ArrowLeft',true],[3030000000,'ArrowLeft',false],
        [3070000000,'ArrowRight',true],[3100000000,'ArrowRight',false]]:[];
    const start=Date.now();
    writeFileSync('build/nav-progress.log','');
    let lastLog=0;
    const checkpoints=[48000000,155000000,236000000,390000000,520000000,800000000,900000000,980000000,1050000000,1120000000,1250000000,1450000000,1700000000,1900000000,2000000000,2100000000,2200000000,2300000000,2500000000,2700000000,3000000000,3300000000,3600000000,4000000000,4500000000,5000000000,6000000000];
    if(process.env.DSF_LONG)checkpoints.push(6500000000,7000000000,7500000000,8000000000,8500000000,9000000000);
    while(Date.now()-start<900000){
        await wait(100);
        const data=await evaluate('location.href==='+JSON.stringify(url)+'&&({r:window.dsf||window.progress,gpu:window.gpu,done:!!window.dsf})');
        if(!data?.r)continue;
        const {r,gpu,done}=data;
        if(done&&r.error)throw Error(r.error);
        if(done||r.blocks>=checkpoints[capture]){
            await evaluate('document.getElementById("screen").scrollIntoView({block:"center"})');
            const times=await evaluate('window.sceneSamples');
            if(times)writeFileSync('build/scene-samples.json',JSON.stringify(times));
            const image=await call('Page.captureScreenshot');
            writeFileSync('build/navigation-'+capture+'.png',Buffer.from(image.data,'base64'));
            writeFileSync('build/navigation-'+capture+'.json',JSON.stringify(data,null,2));
            console.log('capture',capture++,r.blocks,r.reason,r.pc,r.city?.created,gpu?.worldPresents,gpu?.programs,gpu?.skipped,gpu?.error||r.error||'');
            if(done){if(r.error)throw Error(r.error);break}
            if(capture>=checkpoints.length)break;
        }
        if(Date.now()-lastLog>=2000){
            lastLog=Date.now();
            appendFileSync('build/nav-progress.log',JSON.stringify({t:Date.now()-start,blocks:r.blocks,apiCalls:r.apiCalls,wasmMs:Math.round(r.wasmMs),apiMs:Math.round(r.apiMs),presents:r.graphics.presents,draws:r.graphics.draws,cold:r.cold,movie:r.video.decoded,opened:r.video.opened,closed:r.video.closed,gpu:gpu&&{sub:gpu.submissions,present:gpu.worldPresents,submitMs:Math.round(gpu.submitMs),programs:gpu.programs,skipped:gpu.skipped,missing:gpu.missingTextures,reasons:gpu.missingReasons,unsupported:gpu.unsupported,uploadedMB:Math.round(gpu.uploaded/1048576)}})+'\n');
        }
        if(cinematic%2&&r.video.closed===r.video.opened){
            await key('Enter',false);cinematic++;
        }
        if(index>=16&&r.video.opened>=2&&r.video.closed<r.video.opened&&cinematic<64&&r.blocks+r.apiCalls>=next){
            const down=cinematic%2===0;
            await key('Enter',down);cinematic++;
            next=r.blocks+r.apiCalls+(down?4000000:r.video.opened===2?65000000:20000000);
        }
        if(index>=16&&!driving&&r.video.closed>=3&&r.video.closed===r.video.opened&&r.blocks+r.apiCalls>=1250000000){
            await key('ArrowUp',true);driving=true;
            console.log('throttle down',r.blocks,await evaluate('performance.now()'));
        }
        if(driving&&steer.length&&r.blocks>=steer[0][0]){
            const [,code,down]=steer.shift();
            await key(code,down);
            console.log('steer',code,down,r.blocks);
        }
        if(r.blocks+r.apiCalls>=next&&index<16){
            const down=index%2===0;
            await key(index<2?'Escape':'Enter',down);
            next=r.blocks+r.apiCalls+(down?4000000:65000000);index++;
        }
    }
}finally{
    try{
        await key('ArrowUp',false);await key('Enter',false);await key('Escape',false);
        await key('ArrowLeft',false);await key('ArrowRight',false);
        const times=await evaluate('window.sceneSamples');
        if(times)writeFileSync('build/scene-samples.json',JSON.stringify(times));
    }finally{socket.close()}
}
