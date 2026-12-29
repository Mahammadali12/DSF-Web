// Serialize the translated D3D9 COM state using the native bridge.h layout.
// The Wasm renderer owns all GL resources. Guest addresses stay in this worker.
import {uniforms} from '../runtime/sm3.mjs';
import {frameQueue,slotSize} from './shared.mjs';

export function createDraw(cpu,renderer,canvas,options){
    const q=frameQueue();
    renderer.postMessage({shared:q.buffer,audit:options.audit});
    let slot=0,bytes=q.slots[slot],view=new DataView(bytes.buffer,bytes.byteOffset,slotSize);
    let pos=0,frame=0,draws=0,rt=-1,depth=-1;
    const obj=id=>cpu.d3d9.objects.get(id)?.data;
    const stats={frame:0,draws:0,uploads:0,total:0,programs:0,skipped:0};
    function publish(){
        Atomics.store(q.flags,slot,pos);
        renderer.postMessage({slot});
        slot^=1;
        bytes=q.acquire(slot);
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
        const revision=b?.revision??0;
        if(uploads.get(id)===revision)return;
        resources.add(id);
        uploads.set(id,revision);
        if(dds)bytes.set(dds,packet(11,id,dds.length));
        else{
            const start=packet(1,id,12+b.total);
            words(start,size(id));
            bytes.set(cpu.byte.subarray(b.ptr,b.ptr+b.total),start+12);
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
            let count=0;
            return ()=>{
                const v=read();
                let n=1024;
                while(n>count*4&&v[n-1]===0)n--;
                count=Math.max(count,Math.ceil(n/4));
                return new Uint8Array(v.buffer,v.byteOffset,count*16);
            };
        }
        cached={vertex:stage('vs',cursor+12),pixel:stage('ps',cursor+12+fx.vsBytes)};
        programs.set(fx,cached);
        stats.programs++;
        return cached;
    }
    function indexed(d,type,base,min,nv,first,primitives){
        const fx=obj(d.activeEffect),ib=obj(d.indices),decl=obj(d.vdecl)?.elems;
        const count=type===4?3*primitives:type===5||type===6?primitives+2:0;
        const stride=d.streams[0].stride,element=ib?.fmt===102?4:2;
        if(!fx||!stride||!count||!ib?.backing||element*(first+count)>ib.len){stats.skipped++;return}
        const ip=ib.backing+element*first;
        const ix=element===2?new Uint16Array(cpu.byte.buffer,ip,count):new Uint32Array(cpu.byte.buffer,ip,count);
        let low=0xffffffff,high=0;
        for(let k=0;k<count;k++){const x=ix[k];if(x<low)low=x;if(x>high)high=x}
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
            parts.push([j,s.stride,v.backing+start,len]);geometry+=len;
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
        const start=packet(2,d.textures[0],396+vn+pn+144+geometry);
        bytes.fill(0,start,start+396+vn+pn+144);
        const r=d.rs;
        words(start,[shader,declCount]);
        for(let j=0;j<16;j++){
            u(start+8+4*j,d.textures[j]);
            let bits=0;
            for(let k=1;k<=7;k++)bits|=(d.ss.get(j*256+k)&7)<<(3*(k-1));
            u(start+268+4*j,bits);
        }
        words(start+72,[vn/16,pn/16,r[7],r[14]]);
        if(declCount)bytes.set(decl.subarray(0,8*declCount),start+88);
        words(start+216,[r[168],...r.subarray(52,60),r[22],r[23],r[25],r[171]]);
        if(r[174]&&d.scissor){u(start+364,1);bytes.set(d.scissor.subarray(0,16),start+368)}
        words(start+384,[r[175],r[195]]);
        if(vc)bytes.set(vc,start+396);
        if(pc)bytes.set(pc,start+396+vn);
        let a=start+396+vn+pn;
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
            bytes.set(cpu.byte.subarray(src,src+len),a);a+=len;
        }
        u(a,low);bytes.set(cpu.byte.subarray(ip,ip+element*count),a+4);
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
    return {indexed,release,present,clear,fill,stretch,stats};
}
