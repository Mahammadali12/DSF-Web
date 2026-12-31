import {decoder,planar} from './decoder.mjs';
// Bink 1 file ABI and guest-owned planar frame buffers.
export function movies({now=()=>performance.now(),services,alloc,release,processHeap,byte,check,put,u32,string,assets,codec}){
    let present,observe;
    const sessions=new Map(),pool=new Set(),config={};
    const stats={opened:0,decoded:0,decodedMs:0,closed:0};
    const api=(name,n,fn)=>services.set('binkw32.dll!_Bink'+name+'@'+n*4,{n,fn});
    api('SetMemory',2,(a,f)=>{config.alloc=a;config.free=f});
    api('SetIOSize',1,n=>{config.ioSize=n});
    api('SetSoundSystem',2,(fn,data)=>{config.sound=fn;config.data=data;return 1});
    api('SetSoundTrack',2,(n,ids)=>{
        if(n>32)throw Error('Invalid movie track count');
        if(n)check(ids,n*4);
        config.tracks=Array.from({length:n},(_,i)=>u32(ids+4*i));
    });
    api('StartAsyncThread',2,id=>{pool.add(id);return 1});
    api('RequestStopAsyncThread',1,id=>pool.delete(id)?1:0);
    api('WaitStopAsyncThread',1,id=>Number(!pool.has(id)));
    api('FreeGlobals',0,()=>{if(sessions.size)throw Error('Active movie handles')});
    let d,loading;
    async function open(p,flags){
        const memory=(u32(check(p,4))&0xffffff)===0x4b4942;
        const path=memory?null:string(p);
        const f=path&&assets.stat(path);
        const length=memory?u32(check(p+4,4))+8:f?.size;
        if(!length||length<44||length>256*1024*1024)return 0;
        loading??=codec.planar?codec.planar():Promise.resolve(codec()).then(decoder);
        d=await loading;
        const ptr=d.decoder_alloc(length);
        if(!ptr)return 0;
        for(let offset=0;offset<length;offset+=4194304){
            const n=Math.min(length-offset,4194304);
            const src=memory?byte.subarray(check(p+offset,n),p+offset+n):await assets.read(path,offset,n);
            new Uint8Array(d.memory.buffer,ptr+offset,n).set(src);
        }
        const hdr=new DataView(d.memory.buffer,ptr,length);
        const get=i=>hdr.getUint32(i*4,true);
        const frames=get(2),w=get(5),h=get(6),rate=get(7),div=get(8),vf=get(9),n=get(10);
        if((get(0)&0xffffff)!==0x4b4942||!frames||!rate||!div||!w||!h||w>4096||h>4096||n>32||length<44+12*n){
            d.decoder_free(ptr);return 0;
        }
        const tracks=Array.from({length:n},(_,i)=>get(11+2*n+i));
        const handle=d.decoder_open(ptr,length);
        if(handle<0)throw Error('FFmpeg Bink open failed');
        const obj=alloc(processHeap,8,1024);
        if(!obj){d.decoder_close(handle);return 0}
        [w,h,frames,1,0,rate,div,0,flags,vf].forEach((v,i)=>put(obj+4*i,v));
        put(obj+56,n);
        const id=stats.opened+1;
        sessions.set(obj,{id,decoded:0,ordered:true,handle,w,h,frames,rate,div,vf,tracks,start:null,frame:1,base:1,paused:false,video:true,sound:true});
        observe?.({event:'movieOpen',id,frames,w,h});
        stats.opened++;stats.last=[w,h,frames,rate,div];return obj;
    }
    api('Open',2,open);
    function use(name,n,fn){
        api(name,n,(p,...a)=>{
            const m=sessions.get(p);
            if(!m)throw Error('Invalid movie handle in '+name);
            return fn(m,p,...a);
        });
    }
    use('Close',1,(m,p)=>{
        d.decoder_close(m.handle);sessions.delete(p);release(processHeap,0,p);stats.closed++;
        observe?.({event:'movieClose',id:m.id,frames:m.frames,decoded:m.decoded,last:m.last,ordered:m.ordered});
    });
    use('GetTrackID',2,(m,p,i)=>m.tracks[i]??0);
    use('SetSoundOnOff',2,(m,p,v)=>{
        if(m.sound&&!v)d.endAudio?.(m.handle);
        m.sound=!!v;return 1;
    });
    use('SetVideoOnOff',2,(m,p,v)=>{m.video=!!v;return 1});
    use('SetVolume',3,(m,p,t,v)=>{m.volume=v});
    use('Pause',2,(m,p,on)=>{
        if(m.paused!==!!on){
            m.paused=!!on;
            if(m.paused)d.endAudio?.(m.handle);
            else m.start=null;
            observe?.({event:'moviePause',id:m.id,paused:m.paused,frame:m.frame});
        }
        return +m.paused;
    });
    api('GetPlatformInfo',2,()=>0);
    use('GetRealtime',3,(m,p,out,n)=>{
        check(out,56,2);byte.fill(0,out,out+56);put(out,m.frame);put(out+4,m.rate);put(out+8,m.div);
        return 1;
    });
    use('GetFrameBuffersInfo',2,(m,p,out)=>{
        check(out,120,2);
        [2,m.w,m.h,(m.w+1)>>1,(m.h+1)>>1,0].forEach((v,i)=>put(out+4*i,v));
        for(let j=0;j<2;j++)for(let i=0;i<4;i++)put(out+24+48*j+12*i,+(i<3||!!(m.vf&0x100000)));
    });
    use('RegisterFrameBuffers',2,(m,p,fb)=>{m.fb=check(fb,120)});
    use('NextFrame',1,(m,p)=>{if(m.frame<m.frames)m.frame++;put(p+12,m.frame)});
    use('Wait',1,m=>+(m.paused||(m.start!==null&&now()<m.start+1000*m.div*(m.frame-m.base)/m.rate)));
    use('ShouldSkip',1,()=>0);
    use('Goto',3,(m,p,index)=>{
        d.endAudio?.(m.handle);
        m.frame=Math.max(1,Math.min(m.frames,index));m.start=null;put(p+12,m.frame);
        observe?.({event:'movieSeek',id:m.id,frame:m.frame});
        d.decoder_goto_frame(m.handle,m.frame-1);
    });
    function frame(m,p){
        if(m.paused||m.last===m.frame)return 0;
        const t=performance.now(),fb=m.fb,which=fb&&u32(fb+20);
        if(!fb||which>=2)throw Error('Missing movie frame buffers');
        const planes=[];
        for(let i=0;i<((m.vf&0x100000)?4:3);i++){
            const q=fb+24+48*which+12*i,addr=u32(q+4),pitch=u32(q+8);
            const chroma=i===1||i===2,w=chroma?(m.w+1)>>1:m.w,h=chroma?(m.h+1)>>1:m.h;
            if(!addr||pitch<w)throw Error('Invalid movie plane '+i+' pitch '+pitch);
            check(addr,(h-1)*pitch+w,2);planes.push({p:addr,pitch});
        }
        if(d.decode){
            if(!d.decode(m,byte,planes)){put(p+28,1);return 1}
        }else{
            if(d.decoder_do_frame(m.handle)!==0){put(p+28,1);return 1}
            const ptr=d.decoder_get_frame_rgba_ptr(m.handle);
            const pixels=new Uint8Array(d.memory.buffer,ptr,m.w*m.h*4);
            if(m.video)planar(pixels,m.w,m.h,byte,planes);
        }
        if(m.video)present?.(m.w,m.h,byte,planes);
        if(m.start===null){m.start=now();m.base=m.frame}
        put(p+16,m.frame);m.last=m.frame;
        if(++m.decoded!==m.frame)m.ordered=false;
        stats.decoded++;stats.decodedMs+=performance.now()-t;
        return 0;
    }
    use('DoFrame',1,frame);
    use('DoFrameAsync',3,(m,p)=>{m.complete=frame(m,p)===0;return +m.complete});
    use('DoFrameAsyncWait',2,m=>+!!m.complete);
    return {stats,sessions,attach(fn,onMovie){present=fn;observe=onMovie}};
}
