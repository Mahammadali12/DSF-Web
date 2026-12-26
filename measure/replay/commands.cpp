// WebGPU replay frontend. Normalize D3D9 packet state in Wasm. Only the device
// bindings, pipeline creation (including sm3.mjs), and timestamps live in JS.
#include "bridge.h"
#include <emscripten.h>
#include <algorithm>
#include <vector>
#include <cstring>
#include <string>
#include <unordered_map>
using U=unsigned;
using Byte=unsigned char;

EM_JS(void,program,(U id,Byte *p,U v,U f),{
    Module.api.program(id,HEAPU8.slice(p,p+v),HEAPU8.slice(p+v,p+v+f));
});
EM_JS(void,texture,(U id,U w,U h,U fmt,U levels,U layers,Byte *p,U len),{
    Module.api.texture(id,w,h,fmt,levels,layers,HEAPU8.subarray(p,p+len));
});
EM_JS(void,release,(U id),{Module.api.release(id)});
EM_JS(void,surface,(U id,U w,U h,U fp,U depth),{Module.api.surface(id,w,h,fp,depth)});
EM_JS(void,pass,(U color,U depth,U flags,U rgba,float z,U stencil),{Module.api.pass(color,depth,flags,rgba,z,stencil)});
EM_JS(void,blit,(U src,U dst,U w,U h),{Module.api.blit(src,dst,w,h)});
EM_JS(void,pipeline,(U id,U shader,U kind,U stride,U decl,U len,U strides,U depth,U mask,U cull,U ztest,U zwrite,U zfunc,
                     U src,U dst,U op,U alpha,U ref,U st,float slope,float bias),{
    Module.api.pipeline(id,shader,kind,[stride,...HEAPU16.subarray(strides/2,strides/2+15)],
      HEAPU8.slice(decl,decl+len),depth,mask,cull,ztest,zwrite,zfunc,src,dst,op,alpha,ref,
      HEAPU32.slice(st/4,st/4+8),slope,bias);
});
EM_JS(void,resources,(U key,U pipe,U tex,U sampler),{
    Module.api.bind(key,pipe,HEAPU32.subarray(tex/4,tex/4+16),HEAPU32.subarray(sampler/4,sampler/4+16));
});
EM_JS(void,viewport,(U x,U y,U w,U h,float a,float b),{Module.api.viewport(x,y,w,h,a,b)});
EM_JS(void,scissor,(U x,U y,U w,U h),{Module.api.scissor(x,y,w,h)});
EM_JS(void,draw,(U pipe,U group,U vc,U pc,U offsets,U idx,U element,U n,U first,U ref),{
    Module.api.draw(pipe,group,vc,pc,HEAPU32,offsets/4,idx,element,n,first,ref);
});
EM_JS(void,flush,(Byte *p,U n),{Module.api.flush(HEAPU8.subarray(p,p+n))});
EM_JS(void,unsupported,(U op),{Module.api.unsupported(op)});

static U rt,ds;
static bool active;
static std::unordered_map<U,ImageInfo> surfaces{{0,{960,540,22}}};
static Viewport view={0,0,960,540,0,1};
static std::vector<Byte> arena;
static std::unordered_map<std::string,U> pipes,groups;
static U reserve(U size,U align=4){
    U pos=(arena.size()+align-1)&~(align-1);
    arena.resize((pos+size+3)&~3u);
    return pos;
}
static U push(const void*p,U size,U align=4){
    U pos=reserve(size,align);
    if(size)memcpy(arena.data()+pos,p,size);
    return pos;
}
static void setvp(){
    if(!active)return;
    auto &r=surfaces.at(rt);
    if(view.x>=r.width||view.y>=r.height)return;
    viewport(view.x,view.y,std::min(r.width-view.x,view.width),std::min(r.height-view.y,view.height),view.minZ,view.maxZ);
}
static void begin(U flags=0,U color=0,float z=1,U st=0){
    pass(rt,ds,flags,color,z,st);active=true;setvp();
}
static void batch(Header h,Byte*p){
    Pipeline s;memcpy(&s,p,sizeof s);p+=sizeof s;
    U vc=push(p,16*s.vc,256);p+=16*s.vc;
    U pc=push(p,16*s.pc,256);p+=16*s.pc;
    Batch b;memcpy(&b,p,sizeof b);p+=sizeof b;
    if(!active)begin();
    auto r=surfaces.at(rt);
    U kind=(b.effect==8396&&rt&&surfaces.count(h.id))?1:s.shader?0:b.mesh?2:3;
    if(b.type!=4){unsupported(DRAW);return;}
    if(kind){
        s.shader=0;s.ztest=s.zwrite=0;s.cull=0;s.textures[0]=h.id;s.sampler[0]=0;
        if(kind==1){s.stencil[0]=0;b.blend=0;s.colorMask=15;}
        else vc=push(b.transform,sizeof b.transform+sizeof b.tint+sizeof b.mode,256);
    }
    if(!b.blend){b.src=b.dst=s.blendOp=0;}
    if(!b.alphaTest){s.alphaFunc=8;b.alphaRef=0;}
    if(!s.stencil[0])memset(s.stencil,0,sizeof s.stencil);
    U state[]={kind,s.shader,b.stride,!!ds,r.format,s.colorMask,s.cull,s.ztest,s.zwrite,s.zfunc,
               b.src,b.dst,s.blendOp,s.alphaFunc,b.alphaRef};
    std::string key((char*)state,sizeof state);
    key.append((char*)s.decl,s.declCount*sizeof(Attribute));
    key.append((char*)s.extraStride,sizeof s.extraStride);
    key.append((char*)s.stencil,sizeof s.stencil);
    key.append((char*)&s.slopeBias,sizeof(float)*2);
    auto [it,fresh]=pipes.try_emplace(key,pipes.size()+1);
    U pid=it->second;
    if(fresh)pipeline(pid,s.shader,kind,b.stride,U(s.decl),s.declCount*sizeof(Attribute),U(s.extraStride),!!ds,
        s.colorMask,s.cull,s.ztest,s.zwrite,s.zfunc,b.src,b.dst,s.blendOp,s.alphaFunc,b.alphaRef,U(s.stencil),s.slopeBias,s.depthBias);
    for(auto &t:s.textures)if(t==rt)t=0;
    std::string g((char*)&pid,sizeof pid);
    g.append((char*)s.textures,sizeof s.textures);g.append((char*)s.sampler,sizeof s.sampler);
    static U groupId;
    auto [gi,newGroup]=groups.try_emplace(g,groupId+1);
    if(newGroup)resources(++groupId,pid,U(s.textures),U(s.sampler));
    int x=0,y=0,x1=r.width,y1=r.height;
    if(s.scissor){
        x=std::max(x,s.clip[0]);y=std::max(y,s.clip[1]);
        x1=std::min(x1,s.clip[2]);y1=std::min(y1,s.clip[3]);
        if(x>=x1||y>=y1)return;
    }
    scissor(x,y,x1-x,y1-y);
    U offsets[16];
    for(int i=0;i<16;i++){
        U n=(i?s.extraStride[i-1]:b.stride)*b.verts;
        offsets[i]=push(p,n);p+=n;
    }
    U first;memcpy(&first,p,4);p+=4;
    U idx=push(p,b.indices*b.element);
    draw(pid,gi->second,vc,pc,U(offsets),idx,kind==1?0:b.indices?b.element:0,
         kind==1?3:b.indices?b.indices:b.verts,first,s.stencil[5]);
}
void dispatch(Header h,Byte*p){
    switch(h.op){
    case PROGRAM:{
        auto a=*(ProgramSize*)p;program(h.id,p+sizeof a,a.vs,a.ps);break;
    }
    case UPLOAD:case UPLOAD_DDS:{
        Byte *end=p+h.bytes;
        U w,hgt,fmt,levels=0,layers=1;
        if(h.op==UPLOAD_DDS){
            U *d=(U*)p;w=d[4];hgt=d[3];fmt=d[21];levels=std::max(1u,d[7]);layers=6;p+=128;
        }else{
            auto a=*(ImageInfo*)p;w=a.width;hgt=a.height;fmt=a.format;p+=sizeof a;
            if((fmt&0xffffff)==0x545844){
                for(U x=w,y=hgt,n=end-p;n;){
                    U bytes=((x+3)/4)*((y+3)/4)*(fmt>>24=='1'?8:16);
                    if(n<bytes)abort();
                    n-=bytes;levels++;x=std::max(1u,x/2);y=std::max(1u,y/2);
                }
            }else if(end-p==w*hgt){
                std::vector<U> pixels(w*hgt);
                for(U i=0;i<w*hgt;i++)pixels[i]=fmt==28?(0xffffff|(U(p[i])<<24)):(0xff000000u+p[i]*0x10101u);
                texture(h.id,w,hgt,32,1,1,(Byte*)pixels.data(),w*hgt*4);break;
            }else levels=1;
        }
        texture(h.id,w,hgt,fmt,levels,layers,p,end-p);break;
    }
    case TARGET:case DEPTH_TARGET:{
        auto a=*(ImageInfo*)p;
        if(h.id){
            surfaces[h.id]=a;
            surface(h.id,a.width,a.height,a.format>=111&&a.format<=116,h.op==DEPTH_TARGET);
        }
        if(h.op==TARGET){
            rt=h.id;auto r=surfaces.at(rt);view={0,0,r.width,r.height,0,1};
        }else ds=h.id;
        active=false;break;
    }
    case VIEWPORT:view=*(Viewport*)p;setvp();break;
    case CLEAR:{auto a=*(ClearState*)p;begin(a.flags,h.id,a.depth,a.stencil);break;}
    case DRAW:batch(h,p);break;
    case BLIT:{
        auto b=*(Stretch*)p;
        if(b.to){surfaces[b.to]=b.image;surface(b.to,b.image.width,b.image.height,0,0);}
        auto r=surfaces.at(b.to);
        blit(h.id,b.to,r.width,r.height);active=false;break;
    }
    case RELEASE:release(h.id);groups.clear();surfaces.erase(h.id);break;
    case FLIP:active=false;flush(arena.data(),arena.size());arena.clear();break;
    default:unsupported(h.op);
    }
}
