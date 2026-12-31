// Serialize the translated D3D9 COM state using the native bridge.h layout.
// The Wasm renderer owns all GL resources. Guest addresses stay in this worker.
import {uniforms} from '../runtime/sm3.mjs';
import {frameQueue,slotSize} from './shared.mjs';

export function createDraw(cpu,renderer,canvas,options){
    const q=frameQueue();
    renderer.postMessage({shared:q.buffer,canvas,audit:options.audit,benchmark:options.benchmark,breakdown:options.breakdown},[canvas]);
    let slot=0,bytes=q.slots[slot],view=new DataView(bytes.buffer,bytes.byteOffset,slotSize);
    let pos=0,frame=0,draws=0,rt=-1,depth=-1;
    const obj=id=>cpu.d3d9.objects.get(id)?.data;
    const stats={frame:0,draws:0,uploads:0,total:0,programs:0,skipped:0,reused:0,savedBytes:0,rangeHits:0};
    function publish(){
        Atomics.store(q.flags,slot,pos);
        renderer.postMessage({slot});
        slot^=1;
        const start=options.breakdown?performance.now():0;
        bytes=q.acquire(slot);
        if(options.breakdown)stats.waitMs+=performance.now()-start;
        view=new DataView(bytes.buffer,bytes.byteOffset,slotSize);
        pos=0;
    }
    function u(i,n){view.setUint32(i,n,true)}
    function f(i,n){view.setFloat32(i,n,true)}
    function packet(op,id,n){
        if(n+12>slotSize)throw Error('Large draw packet '+n);
        if(pos+n+12>slotSize)publish();
        u(pos,op);u(pos+4,id);u(pos+8,n);
        pos+=12+n;
        return pos-n;
    }
    function words(i,values){for(const v of values){u(i,v);i+=4}}
    function surface(id){
        const s=obj(id);
        if(s?.kind==='backbuffer')return 0;
        return s?.parent||id||0;
    }
    function size(id){
        const t=obj(id);
        return t?[t.w,t.h,t.format]:[1280,720,21];
    }
    const resources=new Set(),uploads=new Map(),programs=new WeakMap();
    function release(id){
        uploads.delete(id);
        if(resources.delete(id))packet(5,id,0);
        if(id===depth)depth=-1;
        if(id===rt)rt=-1;
    }
    function targets(d){
        const color=surface(d.rt[0]||d.backbuffer),z=surface(d.depth);
        if(depth!==z){
            depth=z;
            if(z)resources.add(z);
            words(packet(12,z,12),size(z));
        }
        if(rt!==color){
            rt=color;
            if(rt)resources.add(rt);
            words(packet(7,rt,12),size(rt));
        }
    }
    function texture(id){
        if(!id)return;
        const t=obj(id);
        if(!t)return;
        const b=t.buffers?.get('0:0'),dds=t.dds?.bytes;
        if(!b&&!dds)return;
        const revision=(b?.revision??0)+(t.textureRevision??0);
        if(uploads.get(id)===revision)return;
        resources.add(id);
        uploads.set(id,revision);
        if(dds){const start=packet(11,id,dds.length);bytes.set(dds,start)}
        else{
            const levels=[b];
            let n=b.total;
            if((t.format&0xffffff)===0x545844){
                let w=t.w,h=t.h;
                while(levels.length<16&&(w>1||h>1)){
                    w=Math.max(w>>1,1);h=Math.max(h>>1,1);
                    const next=t.buffers.get('0:'+levels.length);
                    const expected=Math.ceil(w/4)*Math.ceil(h/4)*(t.format===0x31545844?8:16);
                    if(next?.total!==expected)break;
                    levels.push(next);n+=expected;
                }
            }
            let start=packet(1,id,12+n);
            words(start,size(id));start+=12;
            for(const level of levels){
                bytes.set(cpu.byte.subarray(level.ptr,level.ptr+level.total),start);
                start+=level.total;
            }
        }
        stats.uploads++;
    }
    function program(id,fx){
        let cached=programs.get(fx);
        if(cached)return cached;
        const cursor=packet(6,id,12+fx.vsBytes+fx.psBytes);
        words(cursor,[fx.vsBytes,fx.psBytes,fx.length]);
        function stage(k,offset){
            const length=fx[k+'Bytes'];
            bytes.set(cpu.byte.subarray(fx[k],fx[k]+length),offset);
            const read=uniforms(new Uint32Array(cpu.byte.buffer,fx[k],length/4),fx.byName);
            const v=read(),packed=new Uint8Array(v.buffer,v.byteOffset,read.count*16);
            return ()=>{read();return packed};
        }
        cached={vertex:stage('vs',cursor+12),pixel:stage('ps',cursor+12+fx.vsBytes)};
        programs.set(fx,cached);
        stats.programs++;
        return cached;
    }
    // Mirror the renderer's 80 MiB WEB_DRAW dictionary. A cache match
    // requires the exact COM objects, lock versions and source ranges.
    const meshes=new Array(32769);
    let head=0,generation=0;
    function meshTag(ib,ip,count,geometry,parts){
        if(geometry<=256||geometry>512<<10||ib.usage&512)return 0;
        let hash=ip^Math.imul(count,31);
        for(const part of parts){
            if(part[4].usage&512)return 0;
            hash=Math.imul(hash^part[2],16777619);
        }
        const id=((hash^(hash>>>16))&32767)+1,m=meshes[id];
        if(m&&m.ib===ib&&m.version===ib.revision&&m.ip===ip&&m.count===count&&
           m.parts.length===parts.length&&(m.generation===generation||
           (m.generation+1===generation&&m.offset>=head))){
            let match=true;
            for(let i=0;i<parts.length;i++){
                const a=parts[i],b=m.parts[i];
                if(a[2]!==b[2]||a[3]!==b[3]||a[4]!==b[4]||a[5]!==b[5]){match=false;break}
            }
            if(match){stats.reused++;stats.savedBytes+=geometry;return id}
        }
        if(head+geometry>80<<20){head=0;generation++}
        meshes[id]={ib,version:ib.revision,ip,count,parts,offset:head,generation};
        head+=geometry;
        return id|0x80000000;
    }
    // A mesh dictionary hit still needs the original index bounds to
    // validate each stream. Retain them until the next buffer lock.
    const ranges=new Array(16384);
    function indexed(d,type,base,min,nv,first,primitives){
        const fx=obj(d.activeEffect),ib=obj(d.indices),decl=obj(d.vdecl)?.elems;
        const count=type===4?3*primitives:type===5||type===6?primitives+2:0;
        const stride=d.streams[0].stride,element=ib?.fmt===102?4:2;
        if(!fx||!stride||!count||!ib?.backing||element*(first+count)>ib.len){stats.skipped++;return}
        const ip=ib.backing+element*first;
        const key=((ip>>>2)^(ip>>>16)^Math.imul(count,31))&16383;
        const range=ranges[key];
        let low=0xffffffff,high=0;
        if(range&&range.ib===ib&&range.ip===ip&&range.count===count&&range.version===ib.revision){
            low=range.low;high=range.high;stats.rangeHits++;
        }else{
            const ix=element===2?new Uint16Array(cpu.byte.buffer,ip,count):new Uint32Array(cpu.byte.buffer,ip,count);
            for(let k=0;k<count;k++){const x=ix[k];if(x<low)low=x;if(x>high)high=x}
            if(!(ib.usage&512))ranges[key]={ib,ip,count,version:ib.revision,low,high};
        }
        if(low<min||high>=min+nv){stats.skipped++;return}
        const verts=high-low+1,parts=[];
        let geometry=4+element*count;
        let declCount=0,mask=1;
        while(decl&&declCount<16&&declCount*8<decl.length&&decl[declCount*8]!==255){
            mask|=1<<decl[declCount*8];declCount++;
        }
        for(let j=0;j<16;j++)if(mask&(1<<j)){
            const s=d.streams[j],v=obj(s.vb),start=s.offset+(base+low)*s.stride,len=verts*s.stride;
            if(!v?.backing||!len||start<0||start+len>v.len){stats.skipped++;return}
            parts.push([j,s.stride,v.backing+start,len,v,v.revision]);geometry+=len;
        }
        targets(d);
        if(d.viewport){
            const v=d.viewport,h=packet(10,0,24);
            words(h,[v.x,v.y,v.w,v.h]);f(h+16,v.minz);f(h+20,v.maxz);
        }
        const shader=fx.vs&&fx.ps&&![3644,2788,3180].includes(fx.length)?d.activeEffect:0;
        const p=shader?program(shader,fx):null,vc=p?.vertex(),pc=p?.pixel();
        const vn=vc?.length||0,pn=pc?.length||0;
        for(let j=0;j<(shader?16:1);j++)texture(d.textures[j]);
        const tag=shader?meshTag(ib,ip,count,geometry,parts):0;
        const reuse=tag>0;
        let start=packet(tag?13:2,d.textures[0],(tag?4:0)+392+vn+pn+144+(reuse?0:geometry));
        if(tag){u(start,tag);start+=4}
        bytes.fill(0,start,start+392+vn+pn+144);
        const r=d.rs;
        words(start,[shader,declCount]);
        for(let j=0;j<16;j++){
            u(start+8+4*j,d.textures[j]);
            u(start+268+4*j,d.samplers[j]);
        }
        words(start+72,[vn/16,pn/16,r[7],r[14]]);
        if(declCount)bytes.set(decl.subarray(0,8*declCount),start+88);
        u(start+216,r[168]);
        for(let j=0;j<8;j++)u(start+220+4*j,r[52+j]);
        words(start+252,[r[22],r[23],r[25],r[171]]);
        if(r[174]&&d.scissor){u(start+364,1);bytes.set(d.scissor.subarray(0,16),start+368)}
        words(start+384,[r[175],r[195]]);
        if(vc)bytes.set(vc,start+392);
        if(pc)bytes.set(pc,start+392+vn);
        let a=start+392+vn+pn;
        words(a,[type,stride,verts,count,element,r[27],r[19],r[20],r[15],r[24],fx.length,+(fx.length===3644)]);
        for(let j=0;j<4;j++){f(a+48+20*j,1);f(a+112+4*j,1)}
        if(!shader){
            for(const [name,off,n] of [['g_ObjectToScreen',48,64],['g_2dSpritePageTransform',48,64],
                    ['g_vec4TintColour1_Alpha',112,16],['g_vec3TintColour2',128,12]]){
                const param=fx.byName.get(name);
                if(param?.value.length>=n)bytes.set(param.value.subarray(0,n),a+off);
            }
        }
        a+=144;
        for(const [j,step,src,len] of parts){
            if(j)view.setUint16(start+332+2*(j-1),step,true);
            if(!reuse){bytes.set(cpu.byte.subarray(src,src+len),a);a+=len}
        }
        if(!reuse){u(a,low);bytes.set(cpu.byte.subarray(ip,ip+element*count),a+4)}
        draws++;
    }
    function clear(d,flags,color,z,stencil){
        targets(d);
        const a=packet(4,color,12);u(a,flags);f(a+4,z);u(a+8,stencil);
    }
    function fill(id,color){
        const key=surface(id),dims=size(key);
        words(packet(9,key,32),[...dims,color,0,0,dims[0],dims[1]]);
    }
    function stretch(src,srect,dst,drect,filter){
        const from=surface(src),to=surface(dst),s=size(from),t=size(to);
        words(packet(8,from,52),[to,...t,...(srect||[0,0,s[0],s[1]]),...(drect||[0,0,t[0],t[1]]),filter]);
    }
    function present(){
        packet(3,++frame,0);
        stats.frame=frame;stats.draws=draws;stats.total+=draws;
        draws=0;rt=-1;
        publish();
    }
    const draw={flags:q.flags,indexed,release,present,clear,fill,stretch,stats};
    if(options.breakdown){
        stats.waitMs=stats.encodeMs=0;
        for(const name of ['indexed','release','present','clear','fill','stretch']){
            const fn=draw[name];
            draw[name]=(...args)=>{
                const start=performance.now();
                const result=fn(...args);
                stats.encodeMs+=performance.now()-start;
                return result;
            };
        }
    }
    return draw;
}
