import create from '../build/renderer/movies.mjs';
import {readFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import assert from 'node:assert/strict';
const M=await create();
for(const name of ['pips/uid06419_pip01.bik','cinematics/ch9_finale_01.bik']){
 const path='Common/fmv/'+name,buf=readFileSync(path);
 const p=M._malloc(buf.length);M.HEAPU8.set(buf,p);
 const c=M._movie_open(p,buf.length,0);assert(c);
 const wh=buf.readUInt32LE(20)*buf.readUInt32LE(24);
 let audio=0;
 for(let i=1;i<=9;i++){
   const count=M._movie_next(c);assert(count>0);
   audio+=M._movie_bytes(c);
   if(i===1){
    const ptr=M._movie_pixels(c),data=Buffer.from(M.HEAPU8.slice(ptr,ptr+count));
    const out=execFileSync('ffmpeg',['-loglevel','error','-i',path,'-frames:v','1','-an','-pix_fmt',count>1.5*wh?'yuva420p':'yuv420p','-f','rawvideo','-'],{maxBuffer:8<<20});
    const planes=Buffer.concat([out.subarray(0,wh),out.subarray(1.25*wh,1.5*wh),out.subarray(wh,1.25*wh),out.subarray(1.5*wh)]);
    assert(data.equals(planes));
    console.log(name,'planes matched',count);
   }
 }
 console.log('PCM bytes',audio);
 M._movie_close(c);M._free(p);
}
