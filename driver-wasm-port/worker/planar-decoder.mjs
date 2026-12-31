// The local FFmpeg build exports packed Y, Cr, Cb and optional alpha in Bink order.
export async function planarDecoder(port,create){
    create??=(await import('/build/renderer/movies.mjs')).default;
    const M=await create();
    const memory={get buffer(){return M.HEAPU8.buffer}};
    function endAudio(c){
        if(!c.audible)return;
        // A pause or close must stop at the last presented frame. Keep
        // future packets locally so resume needs no seek or re-decode.
        const trim=c.future.reduce((n,p)=>n+p.movie.byteLength/2,0);
        port.postMessage({end:true,trim});
        c.audible=false;
    }
    function pump(c,m){
        while(c.future.length&&c.future[0].frame<m.frame)c.future.shift();
        const send=packet=>{
            if(!packet.movie.byteLength)return;
            port.postMessage({movie:packet.movie});
            c.audible=true;
        };
        if(!c.audible)for(const packet of c.future)send(packet);
        if(c.future[0]?.frame===m.frame)c.future.shift();
        // Accumulate a little over one second of audio in the worklet.
        // Limit startup work to four packets per displayed frame.
        const last=Math.min(m.frames,m.frame+Math.ceil(1.2*m.rate/m.div),Math.max(m.frame,c.audioFrame)+3);
        while(c.audioFrame<last){
            if(!M._movie_next_audio(c.audio))throw Error('Short Bink audio stream');
            if(++c.audioFrame<m.frame)continue;
            const start=M._movie_audio(c.audio),length=M._movie_bytes(c.audio);
            const packet={frame:c.audioFrame,movie:M.HEAPU8.slice(start,start+length).buffer};
            if(c.audioFrame>m.frame)c.future.push(packet);
            send(packet);
        }
    }
    function reset(c){
        endAudio(c);
        if(c.handle)M._movie_close(c.handle);
        if(c.audio)M._movie_close(c.audio);
        c.handle=M._movie_open(c.ptr,c.length,1);
        c.frame=c.audioFrame=0;
        c.future=[];
        if(!c.handle)throw Error('Cannot open Bink stream');
        if(port){
            c.audio=M._movie_open_audio(c.ptr,c.length);
            if(!c.audio)throw Error('Cannot open Bink audio stream');
        }
    }
    return {
        memory,endAudio,decoder_alloc:M._malloc,decoder_free:M._free,
        decoder_open(ptr,length){
            const c={ptr,length};
            reset(c);
            return c;
        },
        decoder_close(c){
            endAudio(c);
            M._movie_close(c.handle);
            if(c.audio)M._movie_close(c.audio);
            M._free(c.ptr);
        },
        decoder_goto_frame(c){reset(c)},
        decode(m,byte,planes){
            const c=m.handle;
            if(c.frame>=m.frame)reset(c);
            let n=0;
            while(c.frame<m.frame){
                n=M._movie_next(c.handle);
                if(!n)return false;
                c.frame++;
            }
            if(m.video){
                let p=M._movie_pixels(c.handle);
                const end=p+n;
                for(let i=0;i<planes.length;i++){
                    const {p:dst,pitch}=planes[i];
                    const small=i===1||i===2;
                    const w=small?(m.w+1)>>1:m.w,h=small?(m.h+1)>>1:m.h;
                    if(p+w*h>end)throw Error('Short decoded plane');
                    if(w===pitch)byte.set(M.HEAPU8.subarray(p,p+w*h),dst);
                    else for(let y=0;y<h;y++)
                        byte.set(M.HEAPU8.subarray(p+y*w,p+(y+1)*w),dst+y*pitch);
                    p+=w*h;
                }
            }
            if(port&&m.sound)pump(c,m);
            return true;
        }
    };
}
