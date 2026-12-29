import create from './movies.mjs';

onmessage=async ({data:{url,mute}})=>{
  const M=await create(), clips=new Map();
  const socket=new WebSocket(url);
  socket.binaryType='arraybuffer';
  socket.onmessage=({data})=>{
    const [op,id,number,muted]=new Uint32Array(data,0,4);
    let clip=clips.get(id);
    if(op===1){
      const ptr=M._malloc(number);
      if(!ptr)throw Error('Bink allocation failed');
      M.HEAPU8.set(new Uint8Array(data,16),ptr);
      clips.set(id,{ptr,number,frame:0,decoder:0});
    }else if(op===3){
      if(clip.audible){
        const pcm=new ArrayBuffer(4);
        postMessage({stream:1,end:true,pcm},[pcm]);
      }
      M._movie_close(clip.decoder);
      M._free(clip.ptr);
      clips.delete(id);
    }else if(op===2){
      if(clip.frame>=number||!clip.decoder){
        M._movie_close(clip.decoder);
        clip.decoder=M._movie_open(clip.ptr,clip.number,+mute);
        clip.frame=0;
      }
      let n=0;
      while(clip.decoder&&clip.frame<number){
        n=M._movie_next(clip.decoder);
        if(!n)break;
        clip.frame++;
      }
      if(!n){socket.send(new ArrayBuffer(0));return;}
      const p=M._movie_pixels(clip.decoder);
      socket.send(M.HEAPU8.subarray(p,p+n));
      const bytes=M._movie_bytes(clip.decoder);
      if(bytes&&!muted&&!mute){
        clip.audible=true;
        const pcm=new Uint8Array(bytes+4), src=M._movie_audio(clip.decoder);
        pcm.set(M.HEAPU8.subarray(src,src+bytes),4);
        postMessage({stream:1,pcm:pcm.buffer},[pcm.buffer]);
      }
    }
  };
};
