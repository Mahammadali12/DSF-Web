// DirectSound mixing is done by the original game. Only transport PCM obtained
// from its secondary buffer. No decoding, synthesis or external audio requests.
export function directSound({com,check,byte,put,u32,alloc,release,processHeap}){
    const buffers=new Map(),invalid=0x80070057,oom=0x8007000e;
    const stats={created:0,plays:0,unlocks:0,bytes:0,pcmBytes:0,peak:0};
    const deviceIID='937e0ac595f334489ef67fa99de50966';
    let link;
    const write=(p,v)=>{put(check(p,4,2),v);return 0};
    function format(p){
        check(p,16);
        const tag=u32(p)&65535,channels=u32(p)>>>16,rate=u32(p+4),bits=u32(p+12)>>>16;
        return {tag,channels,rate,bits,stride:channels*bits/8};
    }
    function cursor(b){
        if(!b.playing)return b.pos;
        const elapsed=Math.floor((performance.now()-b.start)*b.rate/1000)*b.stride;
        if(!b.loop&&elapsed+b.pos>=b.size){b.playing=false;b.pos=0;return 0}
        return (b.pos+elapsed)%b.size;
    }
    function publish(b){
        if(!b.pcm||!link)return;
        Atomics.store(b.control,0,cursor(b)/b.stride);
        Atomics.store(b.control,1,b.playing?(b.loop?2:1):0);
        link({id:b.self,data:b.pcm.buffer,control:b.control.buffer,rate:b.rate,
            versions:b.versions?.buffer});
    }
    function free(s){
        const b=buffers.get(s);
        if(b.pcm&&link)link({id:s,remove:true});
        release(processHeap,0,b.addr);buffers.delete(s);
    }
    const slots={
        3:['GetCaps',1,(s,p)=>{
            const b=buffers.get(s);check(p,20,2);put(p+4,b.flags);put(p+8,b.size);put(p+12,0);put(p+16,0);return 0;
        }],
        4:['GetCurrentPosition',2,(s,play,next)=>{
            const b=buffers.get(s),pos=cursor(b);
            if(play)write(play,pos);
            if(next)write(next,(pos+Math.floor(b.rate/100)*b.stride)%b.size);
            return 0;
        }],
        6:['GetVolume',1,(s,p)=>write(p,buffers.get(s).volume)],
        8:['GetFrequency',1,(s,p)=>write(p,buffers.get(s).rate)],
        9:['GetStatus',1,(s,p)=>{
            const b=buffers.get(s);cursor(b);return write(p,b.playing?(b.loop?5:1):0);
        }],
        11:['Lock',7,(s,off,n,p1,n1,p2,n2,flags)=>{
            const b=buffers.get(s);
            if(flags&1)off=(cursor(b)+Math.floor(b.rate/100)*b.stride)%b.size;
            if(flags&2)n=b.size;
            if(b.lock||off>=b.size||n>b.size||!p1||!n1)return invalid;
            const first=Math.min(n,b.size-off),rest=n-first;
            if(rest&&(!p2||!n2))return invalid;
            write(p1,b.addr+off);write(n1,first);
            if(p2)write(p2,rest?b.addr:0);
            if(n2)write(n2,rest);
            b.lock=[b.addr+off,first,rest?b.addr:0,rest];return 0;
        }],
        12:['Play',3,(s,res,pri,flags)=>{
            const b=buffers.get(s);b.pos=cursor(b);b.start=performance.now();
            b.playing=true;b.loop=!!(flags&1);stats.plays++;publish(b);return 0;
        }],
        13:['SetCurrentPosition',1,(s,pos)=>{
            const b=buffers.get(s);if(pos>=b.size)return invalid;
            b.pos=pos-pos%b.stride;b.start=performance.now();publish(b);return 0;
        }],
        14:['SetFormat',1,(s,p)=>{
            const b=buffers.get(s);if(!(b.flags&1))return invalid;
            Object.assign(b,format(p));return 0;
        }],
        15:['SetVolume',1,(s,v)=>{
            const b=buffers.get(s);b.volume=v|0;Atomics.store(b.control,2,b.volume);return 0;
        }],
        18:['Stop',0,s=>{const b=buffers.get(s);b.pos=cursor(b);b.playing=false;publish(b);return 0}],
        19:['Unlock',4,(s,p1,n1,p2,n2)=>{
            const b=buffers.get(s);
            if(!b.lock||b.lock[0]!==p1||n1>b.lock[1]||n2>b.lock[3]||(n2&&p2!==b.addr))return invalid;
            if(b.pcm){
                b.pcm.set(byte.subarray(p1,p1+n1),p1-b.addr);
                if(n2)b.pcm.set(byte.subarray(p2,p2+n2),0);
                // Publish each touched 128-frame region after copying both spans.
                // Static loops may legitimately repeat, so track streaming writes only.
                if(b.versions&&b.playing&&b.loop){
                    const off=p1-b.addr;
                    if(n1)for(let i=off>>>9;i<(off+n1)/512;i++)Atomics.add(b.versions,i,1);
                    for(let i=0;i<n2/512;i++)Atomics.add(b.versions,i,1);
                }
                // Check both channels on the just-written spans, including
                // a wrap at the end of the ring. Skip old, untouched audio.
                if(stats.peak<32768){
                    let peak=stats.peak;
                    const first=(p1-b.addr)>>>1;
                    for(let i=first;i<first+(n1>>>1);i++)peak=Math.max(peak,Math.abs(b.samples[i]));
                    for(let i=0;i<(n2>>>1);i++)peak=Math.max(peak,Math.abs(b.samples[i]));
                    stats.peak=peak;
                }
                stats.pcmBytes+=n1+n2;
            }
            stats.bytes+=n1+n2;stats.unlocks++;b.lock=null;return 0;
        }],
        20:['Restore',0,()=>0]
    };
    function create(self,desc,out,outer){
        write(out,0);check(desc,20);
        const flags=u32(desc+4),size=u32(desc+8)||65536,p=u32(desc+16);
        const fmt=p?format(p):{rate:48000,channels:2,bits:16,tag:1,stride:4};
        if(outer||size>16*1024*1024||!fmt.stride||size%fmt.stride)return invalid;
        if(!(flags&1)&&(fmt.tag!==1||fmt.channels!==2||fmt.bits!==16))
            throw Error('Unsupported sound format '+JSON.stringify(fmt));
        const addr=alloc(processHeap,8,size);
        if(!addr)return oom;
        const s=com('IDirectSoundBuffer8','49a425682475824d920f50e36ab3ab1e',24,slots,free);
        if(!s){release(processHeap,0,addr);return oom}
        const b={...fmt,addr,size,flags,self:s,pos:0,start:0,volume:0,playing:false,
            control:new Int32Array(new SharedArrayBuffer(12))};
        if(!(flags&1)){
            b.pcm=new Uint8Array(new SharedArrayBuffer(size));
            b.samples=new Int16Array(b.pcm.buffer);
            if(size>=1024)b.versions=new Int32Array(new SharedArrayBuffer(4*Math.ceil(size/512)));
        }
        buffers.set(s,b);stats.created++;return write(out,s);
    }
    const methods={
        3:['CreateSoundBuffer',3,create],
        4:['GetCaps',1,(s,p)=>{
            if(u32(check(p,4))<96)return invalid;
            check(p,96,2);byte.fill(0,p+4,p+96);
            put(p+4,0xf1f);put(p+8,8000);put(p+12,48000);put(p+16,1);return 0;
        }],
        6:['SetCooperativeLevel',2,(s,wnd,level)=>level>=1&&level<=4?0:invalid],
        8:['GetSpeakerConfig',1,(s,out)=>write(out,4)],
        10:['Initialize',1,(s,id)=>id?0x88780078:0]
    };
    return {stats,buffers,deviceIID,create:()=>com('IDirectSound8',deviceIID,12,methods),
        attach(fn){link=fn;for(const b of buffers.values())publish(b)}};
}
