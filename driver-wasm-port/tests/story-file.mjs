// Exercise the complete local intro independently of the Story script's
// pause/close decisions. This is a decoder test, with no real-time pacing.
import {openSync,readSync,fstatSync,closeSync} from 'node:fs';
import assert from 'node:assert/strict';
import create from '../build/renderer/movies.mjs';
import {planarDecoder} from '../worker/planar-decoder.mjs';
import {movies} from '../runtime/movies.mjs';

const fd=openSync(new URL('../../Common/fmv/cinematics/ch0_introduction_01.bik',import.meta.url),'r');
const byte=new Uint8Array(6<<20),word=new Uint32Array(byte.buffer);
const check=(p,n)=>{assert(p>0&&p+n<=byte.length);return p};
const put=(p,v)=>word[p/4]=v,u32=p=>word[p/4];
const services=new Map(),events=[];
let presents=0,samples=0,peak=0,ends=0,released=0;
const port={postMessage(data){
    if(data.end){ends++;assert.equal(data.trim,0);return}
    const pcm=new Int16Array(data.movie);
    samples+=pcm.length;
    for(const v of pcm)peak=Math.max(peak,Math.abs(v));
}};
const video=movies({services,byte,put,u32,check,alloc:()=>1024,release:()=>released++,
    codec:{planar:()=>planarDecoder(port,create)},string:()=>'intro',
    assets:{stat:()=>fstatSync(fd),read(_,offset,n){
        const chunk=Buffer.alloc(n);
        assert.equal(readSync(fd,chunk,0,n,offset),n);
        return chunk;
    }}});
video.attach(()=>presents++,row=>events.push(row));
const call=(name,...args)=>services.get('binkw32.dll!_Bink'+name+'@'+(4*args.length)).fn(...args);
const handle=await call('Open',16,0);
closeSync(fd);
assert(handle);
const {frames,w,h}=events[0],fb=2048;
assert.deepEqual([frames,w,h],[5167,1280,720]);
call('GetFrameBuffersInfo',handle,fb);
let offset=4096;
for(let k=0;k<2;k++)for(let j=0;j<4;j++){
    const plane=fb+24+48*k+12*j;
    const chroma=j===1||j===2,pitch=chroma?w/2:w;
    put(plane+4,offset);
    put(plane+8,pitch);
    offset+=pitch*(chroma?h/2:h);
}
call('RegisterFrameBuffers',handle,fb);
for(let i=1;i<=frames;i++){
    put(fb+20,i%2);
    assert.equal(call('DoFrame',handle),0);
    assert.equal(u32(handle+16),i);
    call('NextFrame',handle);
}
call('Close',handle);
call('FreeGlobals');
assert.deepEqual(events[1],{event:'movieClose',id:1,frames,decoded:frames,last:frames,ordered:true});
assert.equal(presents,frames);
assert.equal(released,1);
assert.equal(ends,1);
assert(peak>0&&samples>0);
console.log(JSON.stringify({events,presents,samples,peak,ends,released,decodedMs:video.stats.decodedMs}));
