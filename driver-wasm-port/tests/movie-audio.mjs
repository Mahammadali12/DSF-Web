// Compare the audio-only demuxer with the normal combined FFmpeg decoder.
// Reconstruct exactly the samples available up to each paused movie frame.
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import create from '../build/renderer/movies.mjs';
import {planarDecoder} from '../worker/planar-decoder.mjs';

const input=readFileSync(new URL('../../Common/fmv/pips/uid06419_pip01.bik',import.meta.url));
const M=await create();
const ptr=M._malloc(input.length);
M.HEAPU8.set(input,ptr);
const ref=M._movie_open(ptr,input.length,0);
assert(ref);
const count=input.readUInt32LE(8),expected=[];
for(let i=0;i<count;i++){
    assert(M._movie_next(ref)>0);
    const start=M._movie_audio(ref);
    expected.push(Buffer.from(M.HEAPU8.slice(start,start+M._movie_bytes(ref))));
}
M._movie_close(ref);
assert(Buffer.concat(expected).length>0);
let heard=Buffer.alloc(0),trims=0;
const decoder=await planarDecoder({postMessage(packet){
    if(packet.movie)heard=Buffer.concat([heard,Buffer.from(packet.movie)]);
    if(packet.end){
        if(packet.trim)trims++;
        heard=heard.subarray(0,heard.length-2*packet.trim);
    }
}},async()=>M);
const handle=decoder.decoder_open(ptr,input.length);
const m={handle,frames:count,rate:input.readUInt32LE(28),div:input.readUInt32LE(32),video:false,sound:true};
for(let i=1;i<=count;i++){
    m.frame=i;
    assert(decoder.decode(m,null,[]));
    if([1,24,42,84,count].includes(i)){
        decoder.endAudio(handle);
        assert(heard.equals(Buffer.concat(expected.slice(0,i))),'PCM mismatch after pause '+i);
    }
}
assert(trims>=3);
decoder.decoder_goto_frame(handle,10);
m.frame=11;
heard=Buffer.alloc(0);
assert(decoder.decode(m,null,[]));
decoder.decoder_close(handle);
assert(heard.equals(expected[10]));
console.log(count,'movie audio frames matched including pause, resume, seek and close');
