// Direct3D 9 COM objects, D3DX helpers, and resource state.
import {VT} from './d3d9_tables.mjs';

const CAPS_HEX=
'010000000000000000000200000002e0a00300000f00008001000000f0be1b00f2ce2f0091217307ff000000ff3f0000ff3f0000ff000000'+
'08420800c5ec0100000703030003030300030303033f0000003f0000001f00000000400000004000000008000000200000004000001000000'+
'f902155020bcbecc20bcbecc20bcbe4c20bcbe4c00000000ff01000008001800fffffe0308000000080000007b010000ff00000006000000'+
'04000000ff00000000000046ffffff00ffffff0010000000ff0000000003feff002000000003ffff00e07f47510000000000000000000000'+
'000000000000000001000000ff0300000400000000030003010000001800000020000000040000001f000000180000002000000004000000'+
'00020000001b031bffffffffffff00000080000000100000';
const CAPS=new Uint8Array(CAPS_HEX.length/2);
for(let i=0;i<CAPS.length;i++)CAPS[i]=parseInt(CAPS_HEX.substr(i*2,2),16);
{
    const c=new DataView(CAPS.buffer);
    c.setUint32(12,c.getUint32(12,true)&~0x40000000,true); // D3DCAPS2_CANAUTOGENMIPMAP
    c.setUint32(32,c.getUint32(32,true)&~0x00040000,true); // MRT independent bit depths
    c.setUint32(160,8,true);   // MaxActiveLights
    c.setUint32(168,4,true);   // MaxVertexBlendMatrices
    c.setUint32(172,7,true);   // MaxVertexBlendMatrixIndex
    c.setUint32(200,256,true); // MaxVertexShaderConst
}

const OK=0, INVALIDCALL=0x8876086c, NOTFOUND=0x88760866, OUTOFMEMORY=0x8007000e;
const E_NOINTERFACE=0x80004002, E_INVALIDARG=0x80070057, E_FAIL=0x80004005;
const D3DERR_NOTAVAILABLE=0x8876086a;

export function installD3D9(ctx){
    const {register,services,alloc,release,processHeap:heap,check,byte,put,u32,string} = ctx;
    const dv=new DataView(byte.buffer);
    const live=new Map(), vts=new Map(), handlers=new Map();
    let renderer;
    const planes=new Map();
    const stats={requests:0,draws:0,presents:0,textures:0,vs:0,ps:0,unimplemented:{}};
    const f32=a=>dv.getFloat32(a,true);
    const putF=(p,v)=>{check(p,4,2);dv.setFloat32(p,v,true)};
    const w32=(p,v)=>{if(p)put(check(p,4,2),v>>>0)};
    function cstr(p){
        if(!p)return '';
        check(p,1);let s='';
        for(let i=0;i<65536;i++){
            const c=byte[p+i];if(!c)return s;s+=String.fromCharCode(c);
            if((i&1023)===1023)check(p+i+1,1);
        }
        throw RangeError('Unterminated string');
    }
    function bstr(addr,maxLen){
        let n=0;
        while(n<maxLen && byte[addr+n])n++;
        if(n>=maxLen)return null;
        let s='';for(let i=0;i<n;i++)s+=String.fromCharCode(byte[addr+i]);
        return s;
    }
    function allocStr(s){
        const p=alloc(heap,8,s.length+1);
        if(!p)throw Error('Out of heap for string');
        for(let i=0;i<s.length;i++)byte[p+i]=s.charCodeAt(i)&255;
        byte[p+s.length]=0;
        return p;
    }
    function ensureVt(type){
        let v=vts.get(type);
        if(v)return v;
        const methods=VT[type];
        if(!methods)throw Error('Unknown D3D type '+type);
        const vt=alloc(heap,8,methods.length*4);
        if(!vt)throw Error('Out of heap for vtable '+type);
        v={vt,methods};vts.set(type,v);
        for(let j=0;j<methods.length;j++){
            const [name,argc]=methods[j];
            const token=register(type,name);
            // Resolve the table once. The common COM calls need no JS
            // argument array, spread or per-call string classification.
            const fn=handlers.get(type)?.[name];
            const counter=name.startsWith('Draw')?'draws':
                ({Present:'presents',CreateTexture:'textures',CreateVertexShader:'vs',CreatePixelShader:'ps'})[name];
            if(argc>9)throw Error('D3D arity '+name);
            services.set(type.toLowerCase()+'!'+name,{n:argc+1,fn:(self,a,b,c,d,e,f,g,h,i)=>{
                stats.requests++;
                if(counter)stats[counter]++;
                const o=live.get(self);
                if(!o||o.type!==type)throw Error('Invalid '+type+' 0x'+self.toString(16)+' call '+name);
                if(j===0){
                    if(!b)return E_INVALIDARG;
                    put(check(b,4,2),self);o.refs++;return OK;
                }
                if(j===1){o.refs++;return o.refs;}
                if(j===2)return unref(self);
                if(!fn){stats.unimplemented[type+"."+name]=(stats.unimplemented[type+"."+name]||0)+1;return 0}
                return fn(self,o,a,b,c,d,e,f,g,h,i);
            }});
            put(vt+4*j,token);
        }
        return v;
    }
    function newCom(type,data){
        const v=ensureVt(type);
        const self=alloc(heap,8,4);
        if(!self)return 0;
        put(self,v.vt);
        live.set(self,{type,refs:1,data});
        return self;
    }
    function addref(self){const o=live.get(self);if(o)o.refs++;return o?o.refs:0}
    function unref(self){
        const o=live.get(self);
        if(!o)return 0;
        if(--o.refs>0)return o.refs;
        renderer?.release?.(self);
        live.delete(self);
        try{o.data.free?.(o.data)}catch(e){throw e}
        release(heap,0,self);
        return 0;
    }
    function h(type,obj){handlers.set(type,obj);}
    const add=addref, rel=unref;
    let globalDevice=0, displayW=1280, displayH=720, displayFmt=22;
    let nextVs=0x1001, nextPs=0x2001, frameNo=0;
    const vsDefs=new Map(), psDefs=new Map();

    // ---- common resource pieces ----
    const sharedBase={
        SetPrivateData:()=>OK, GetPrivateData:(s,o,guid_,out,sz)=>{w32(sz,0);return E_FAIL},
        FreePrivateData:()=>OK, SetPriority:()=>0, GetPriority:()=>0, PreLoad:()=>{},
    };
    const deviceOf=(s,o)=>o.data.device||globalDevice;
    const getDevice=(s,o,out)=>{if(!out)return INVALIDCALL;put(check(out,4,2),deviceOf(s,o));return OK};

    // ---- textures/cubemaps/volumetextures ----
    function maxLevels(t){
        let n=1,size=Math.max(t.w,t.h,t.d||0);
        while(size>1&&n<16){size>>=1;n++}
        return n;
    }
    function levelCount(t){
        const n=maxLevels(t);
        return t.levels&&t.levels<n?t.levels:n;
    }
    function texDesc(t,lvl){
        const s={w:Math.max(1,t.w>>lvl),h:Math.max(1,t.h>>lvl),d:Math.max(1,(t.d||1)>>lvl)};
        return s;
    }
    function writeSurfaceDesc(t,lvl,p){
        if(!p)return INVALIDCALL;
        check(p,32,2);
        const d=texDesc(t,lvl);
        put(p,t.format);put(p+4,1);put(p+8,t.usage||0);put(p+12,t.pool||0);
        put(p+16,t.ms||0);put(p+20,t.msq||0);put(p+24,d.w);put(p+28,d.h);
        return OK;
    }
    function formatBytes(f){
        let block=1,bytes=4;
        if(f===20)bytes=3;
        if(f===28||f===50||f===41)bytes=1;
        if((f>=23&&f<=26)||f===29||f===30||f===51||f===60||f===81||f===111)bytes=2;
        if(f===112||f===114)bytes=4;
        if(f===36||f===110||f===113||f===115)bytes=8;
        if(f===116)bytes=16;
        if(f>=0x31545844&&f<=0x35545844&&(f&0xffffff)===0x545844){block=4;bytes=f===0x31545844?8:16}
        return {block,bytes};
    }
    function lockLevel(t,level,lockedRect,rectPtr,flags,face=0){
        if(!lockedRect||level>=levelCount(t))return INVALIDCALL;
        const d=texDesc(t,level),{block,bytes}=formatBytes(t.format);
        let x=0,y=0;
        if(rectPtr){
            check(rectPtr,16);
            const l=u32(rectPtr),tp=u32(rectPtr+4),r=u32(rectPtr+8),b=u32(rectPtr+12);
            if(l>=r||tp>=b||r>d.w||b>d.h)return INVALIDCALL;
            x=Math.floor(l/block);y=Math.floor(tp/block);
        }
        const pitch=Math.ceil(d.w/block)*bytes, rows=Math.ceil(d.h/block), total=pitch*rows;
        if(!total||total>0x20000000)return INVALIDCALL;
        t.buffers??=new Map();
        const key=face+':'+level;
        let buf=t.buffers.get(key);
        if(!buf){
            const ptr=alloc(heap,8,total);if(!ptr)return OUTOFMEMORY;
            buf={ptr,pitch,total};t.buffers.set(key,buf);
        }
        if(t.format===50)planes.set(buf.ptr,buf);
        t.textureRevision=(t.textureRevision||0)+1;
        buf.revision=(buf.revision||0)+1;
        check(lockedRect,8,2);
        put(lockedRect,buf.pitch);put(lockedRect+4,buf.ptr+y*pitch+x*bytes);
        return OK;
    }
    function unlockLevel(){return OK}
    function makeSurfaceView(parent,level,face,type){
        const po=live.get(parent);
        if(!po||level>=levelCount(po.data))return 0;
        const data={device:deviceOf(parent,po),parent,level,face:face||0,kind:'view',
            w:Math.max(1,po.data.w>>level),h:Math.max(1,po.data.h>>level),
            format:po.data.format,usage:po.data.usage||0,pool:po.data.pool||0,
            free:()=>addref(parent)};
        // Make the view hold a real reference.
        const view=newCom(type||'IDirect3DSurface9',data);
        if(view){
            data.free=()=>unref(parent);
            addref(parent);
        }
        return view;
    }
    const textureBase={
        GetDevice:getDevice,
        SetLOD:()=>0, GetLOD:()=>0,
        GetLevelCount:(s,o)=>levelCount(o.data),
        SetAutoGenFilterType:()=>OK, GetAutoGenFilterType:()=>1,
        GenerateMipSubLevels:()=>{},
        GetLevelDesc:(s,o,level,p)=>writeSurfaceDesc(o.data,level,p),
        GetSurfaceLevel:(s,o,level,out)=>{
            if(!out||level>=levelCount(o.data))return INVALIDCALL;
            const v=makeSurfaceView(s,level,0,'IDirect3DSurface9');
            if(!v)return OUTOFMEMORY;
            put(check(out,4,2),v);return OK;
        },
        LockRect:(s,o,level,locked,rect,flags)=>lockLevel(o.data,level,locked,rect,flags,0),
        UnlockRect:()=>OK, AddDirtyRect:()=>OK,
        GetType:()=>3,
        freeView:null,
    };
    function freeTexture(t){
        if(t.buffers)for(const b of t.buffers.values()){
            planes.delete(b.ptr);release(heap,0,b.ptr);
        }
        t.buffers=null;
    }
    function makeTexture(device,w,h,levels,usage,format,pool,shape,extra={}){
        if(!w||!h||w>16384||h>16384)return 0;
        const data={device,kind:'texture',shape,w,h,levels:levels||0,usage:usage||0,format:format>>>0,pool:pool||0,...extra};
        data.free=()=>freeTexture(data);
        return newCom(extra.comType||'IDirect3DTexture9',data);
    }
    const texHandlers={...sharedBase,...textureBase};
    h('IDirect3DTexture9',texHandlers);
    h('IDirect3DCubeTexture9',{...texHandlers,
        GetType:()=>5,
        GetSurfaceLevel:(s,o,face,level,out)=>{
            if(!out||level>=levelCount(o.data))return INVALIDCALL;
            const v=makeSurfaceView(s,level,face,'IDirect3DSurface9');
            if(!v)return OUTOFMEMORY;put(check(out,4,2),v);return OK;
        },
        GetCubeMapSurface:(s,o,face,level,out)=>{
            if(!out||level>=levelCount(o.data))return INVALIDCALL;
            const v=makeSurfaceView(s,level,face,'IDirect3DSurface9');
            if(!v)return OUTOFMEMORY;put(check(out,4,2),v);return OK;
        },
        LockRect:(s,o,face,level,locked,rect,flags)=>lockLevel(o.data,level,locked,rect,flags,face),
        UnlockRect:()=>OK, AddDirtyRect:()=>OK,
    });
    h('IDirect3DVolumeTexture9',{...texHandlers,
        GetType:()=>4,
        GetLevelDesc:(s,o,level,p)=>{
            if(!p||level>=levelCount(o.data))return INVALIDCALL;
            check(p,36,2);byte.fill(0,p,p+36);
            const d=texDesc(o.data,level);
            put(p,o.data.format);put(p+4,2);put(p+8,o.data.usage|0);put(p+12,o.data.pool|0);
            put(p+24,d.w);put(p+28,d.h);put(p+32,d.d);
            return OK;
        },
        GetVolumeLevel:(s,o,level,out)=>{
            if(!out||level>=levelCount(o.data))return INVALIDCALL;
            const v=makeSurfaceView(s,level,0,'IDirect3DVolume9');
            if(!v)return OUTOFMEMORY;put(check(out,4,2),v);return OK;
        },
        LockBox:(s,o,level,locked,box,flags)=>lockLevel(o.data,level,locked,box,flags,0),
        UnlockBox:()=>OK, AddDirtyBox:()=>OK,
    });

    // ---- surfaces / volumes ----
    function surfaceInfo(s,o){
        if(o.data.kind==='view'){
            const p=o.data.parent,po=live.get(p);
            return {parent:p,pdata:po.data,level:o.data.level,face:o.data.face};
        }
        return {parent:0,pdata:o.data,level:0,face:0};
    }
    const surfaceHandlers={...sharedBase,
        GetDevice:getDevice, GetType:()=>1,
        GetContainer:(s,o,riid,out)=>{
            if(!out)return INVALIDCALL;
            const info=surfaceInfo(s,o);
            if(!info.parent){put(check(out,4,2),0);return E_NOINTERFACE}
            addref(info.parent);put(check(out,4,2),info.parent);return OK;
        },
        GetDesc:(s,o,p)=>{
            const info=surfaceInfo(s,o);
            const r=writeSurfaceDesc(info.pdata,info.level,p);
            if(r===OK&&o.data.freeView===undefined){}return r;
        },
        LockRect:(s,o,locked,rect,flags)=>{
            const info=surfaceInfo(s,o);
            if(info.parent)return lockLevel(info.pdata,info.level,locked,rect,flags,info.face);
            return lockLevel(o.data,0,locked,rect,flags,0);
        },
        UnlockRect:()=>OK,
        GetDC:(s,o,out)=>{w32(out,0);return OK}, ReleaseDC:()=>OK,
    };
    h('IDirect3DSurface9',surfaceHandlers);
    h('IDirect3DVolume9',{...sharedBase,
        GetDevice:getDevice, GetType:()=>2,
        GetContainer:(s,o,riid,out)=>{
            if(!out)return INVALIDCALL;const info=surfaceInfo(s,o);
            if(!info.parent){put(check(out,4,2),0);return E_NOINTERFACE}
            addref(info.parent);put(check(out,4,2),info.parent);return OK;
        },
        GetDesc:(s,o,p)=>{
            if(!p)return INVALIDCALL;check(p,36,2);byte.fill(0,p,p+36);
            const info=surfaceInfo(s,o),d=info.pdata;
            put(p,d.format);put(p+4,2);put(p+8,d.usage|0);put(p+12,d.pool|0);
            put(p+24,Math.max(1,d.w>>info.level));put(p+28,Math.max(1,d.h>>info.level));put(p+32,Math.max(1,(d.d||1)>>info.level));
            return OK;
        },
        LockBox:(s,o,locked,box,flags)=>{const info=surfaceInfo(s,o);if(info.parent)return lockLevel(info.pdata,info.level,locked,box,flags,0);return INVALIDCALL},
        UnlockBox:()=>OK,
    });

    // ---- vertex / index buffers ----
    function bufferLock(o,off,size,out){
        if(!out)return INVALIDCALL;
        const len=o.data.len;
        if(off>len)return INVALIDCALL;
        if(!size)size=len-off;
        if(size>len-off)return INVALIDCALL;
        if(!o.data.backing){
            o.data.backing=alloc(heap,8,Math.max(1,len));
            if(!o.data.backing)return OUTOFMEMORY;
        }
        o.data.revision=(o.data.revision||0)+1;
        put(check(out,4,2),o.data.backing+off);return OK;
    }
    function bufferDesc(o,p,isVB){
        if(!p)return INVALIDCALL;check(p,24,2);
        put(p,100);put(p+4,isVB?6:7);put(p+8,o.data.usage);put(p+12,o.data.pool);
        put(p+16,o.data.len);if(isVB)put(p+20,o.data.fvf);
        return OK;
    }
    const vbHandlers={...sharedBase,
        GetDevice:getDevice,GetType:()=>6,
        Lock:(s,o,off,size,out,flags)=>bufferLock(o,off,size,out),
        Unlock:()=>OK,
        GetDesc:(s,o,p)=>bufferDesc(o,p,true),
    };
    const ibHandlers={...sharedBase,
        GetDevice:getDevice,GetType:()=>7,
        Lock:(s,o,off,size,out,flags)=>bufferLock(o,off,size,out),
        Unlock:()=>OK,
        GetDesc:(s,o,p)=>{if(!p)return INVALIDCALL;check(p,20,2);
            put(p,o.data.fmt);put(p+4,7);put(p+8,o.data.usage);put(p+12,o.data.pool);put(p+16,o.data.len);return OK},
    };
    h('IDirect3DVertexBuffer9',vbHandlers);
    h('IDirect3DIndexBuffer9',ibHandlers);

    // ---- shaders, declarations, state blocks, queries ----
    function makeVdcl(device,declPtr){
        if(!declPtr)return 0;
        const elems=[];check(declPtr,8);
        for(let i=0;i<64;i++){
            check(declPtr+8*i,8);
            const e=Array.from(byte.subarray(declPtr+8*i,declPtr+8*i+8));
            elems.push(...e);
            if(byte[declPtr+8*i]===255)break;
        }
        return newCom('IDirect3DVertexDeclaration9',{device,elems:new Uint8Array(elems),free:null});
    }
    h('IDirect3DVertexDeclaration9',{...sharedBase,
        GetDevice:getDevice,
        GetDeclaration:(s,o,pElems,pNum)=>{
            if(!pNum)return INVALIDCALL;
            const count=Math.floor(o.data.elems.length/8);
            put(check(pNum,4,2),count);
            if(pElems){check(pElems,o.data.elems.length,2);byte.set(o.data.elems,pElems)}
            return OK;
        },
    });
    h('IDirect3DStateBlock9',{...sharedBase,GetDevice:getDevice,Capture:()=>OK,Apply:()=>OK});
    h('IDirect3DQuery9',{...sharedBase,
        GetDevice:getDevice,GetType:(s,o)=>o.data.qtype,
        GetDataSize:()=>4,Issue:()=>OK,
        GetData:(s,o,p,size,flags)=>{
            if(p&&size){check(p,size,2);byte.fill(0,p,p+size);if(size>=4)put(p,o.data.qtype===9?1024:1)}
            return OK;
        },
    });
    h('IDirect3DSwapChain9',{...sharedBase,
        Present:(s,o,src,dst,wnd,dirty)=>{frameNo++;ctx.clock?.present();renderer?.present();return OK},
        GetFrontBufferData:(s,o,surf)=>OK,
        GetBackBuffer:(s,o,idx,bbtype,out)=>{
            if(!out)return INVALIDCALL;
            const dev=o.data.device,d=live.get(dev);
            const obj=d.data.getBackbuffer();
            addref(obj);put(check(out,4,2),obj);return OK;
        },
        GetRasterStatus:(s,o,out)=>{if(out){check(out,8,2);put(out,0);put(out+4,0)}return OK},
        GetDisplayMode:(s,o,out)=>{if(out){check(out,16,2);put(out,o.data.width);put(out+4,o.data.height);put(out+8,60);put(out+12,o.data.format)}return OK},
        GetDevice:(s,o,out)=>{if(!out)return INVALIDCALL;put(check(out,4,2),o.data.device);return OK},
        GetPresentParameters:(s,o,out)=>{if(!out)return INVALIDCALL;check(out,56,2);byte.fill(0,out,out+56);
            put(out,o.data.width);put(out+4,o.data.height);put(out+8,o.data.format);put(out+32,1);return OK},
    });

    // ---- device ----
    const D3DTS_VIEW=2, D3DTS_PROJECTION=3, D3DTS_TEXTURE0=16, D3DTS_WORLD=256;
    function identityMatrix(){
        const m=new Uint8Array(64),f=new Float32Array(m.buffer);
        f[0]=f[5]=f[10]=f[15]=1;return m;
    }
    const IDENTITY=identityMatrix();
    function deviceDefaults(device,d3d,width,height,format,hwnd,flags,autoDepth,depthFmt,pp){
        const rs=new Uint32Array(256);
        const defs={7:1,14:1,19:2,20:1,22:3,23:4,25:8,168:15,171:1,53:1,54:1,55:1,56:8,58:0xffffffff,59:0xffffffff};
        for(const k in defs)rs[k]=defs[k];
        return {
            d3d,width,height,format,hwnd,windowed:1,flags,autoDepth,depthFmt,
            backbuffer:0,swapchain:0,rt:[0,0,0,0],depth:0,
            rs,textures:new Array(16).fill(0),tss:new Map(),ss:new Map(),samplers:new Uint32Array(16),
            transforms:new Map(),streams:Array.from({length:16},()=>({vb:0,offset:0,stride:0})),
            streamFreq:new Uint32Array(16),indices:0,vdecl:0,fvf:0,
            vs:0,ps:0,
            vsF:new Uint8Array(256*16),vsI:new Uint8Array(256*16),vsB:new Uint8Array(256*4),
            psF:new Uint8Array(256*16),psI:new Uint8Array(256*16),psB:new Uint8Array(256*4),
            material:new Uint8Array(68),lights:new Map(),lightEnabled:new Map(),
            clipPlanes:new Map(),palette:0,inScene:false,activeEffect:0,
            stateBlockRecording:false,lastClear:null,
            getBackbuffer(){
                if(!this.backbuffer){
                    this.backbuffer=newCom('IDirect3DSurface9',{
                        device,kind:'backbuffer',w:this.width,h:this.height,levels:1,format:this.format,
                        usage:0,pool:0,free:()=>freeTexture(this.backbufferData||{})});
                    // keep surface data on object below
                    const bb=live.get(this.backbuffer);
                    if(bb){Object.assign(bb.data,{kind:'backbuffer',w:this.width,h:this.height,levels:1,format:this.format,usage:0,pool:0,device});bb.data.free=()=>{};}
                }
                return this.backbuffer;
            }
        };
    }
    const devHandlers={...sharedBase,
        QueryInterface:null,
        TestCooperativeLevel:()=>OK,
        GetAvailableTextureMem:()=>0x0f000000,
        EvictManagedResources:()=>OK,
        GetDirect3D:(s,o,out)=>{if(!out)return INVALIDCALL;addref(o.data.d3d);put(check(out,4,2),o.data.d3d);return OK},
        GetDeviceCaps:(s,o,p)=>{if(!p)return INVALIDCALL;check(p,304,2);byte.set(CAPS,p);return OK},
        GetDisplayMode:(s,o,i,p)=>{if(!p)return INVALIDCALL;check(p,16,2);put(p,o.data.width);put(p+4,o.data.height);put(p+8,60);put(p+12,o.data.format);return OK},
        GetCreationParameters:(s,o,p)=>{if(!p)return INVALIDCALL;check(p,16,2);put(p,0);put(p+4,1);put(p+8,o.data.hwnd);put(p+12,o.data.flags);return OK},
        SetCursorProperties:()=>OK, SetCursorPosition:()=>{}, ShowCursor:()=>1,
        CreateAdditionalSwapChain:(s,o,pp,out)=>{
            if(!out||!pp)return INVALIDCALL;
            check(pp,56);
            const w=u32(pp)||o.data.width,h=u32(pp+4)||o.data.height,f=u32(pp+8)||o.data.format;
            const sc=newCom('IDirect3DSwapChain9',{device:s,width:w,height:h,format:f,free:()=>{}});
            if(!sc)return OUTOFMEMORY;put(check(out,4,2),sc);return OK;
        },
        GetSwapChain:(s,o,i,out)=>{
            if(!out)return INVALIDCALL;if(i!==0)return INVALIDCALL;
            if(!o.data.swapchain){
                o.data.swapchain=newCom('IDirect3DSwapChain9',{device:s,width:o.data.width,height:o.data.height,format:o.data.format,free:()=>{}});
                if(!o.data.swapchain)return OUTOFMEMORY;
            }
            addref(o.data.swapchain);put(check(out,4,2),o.data.swapchain);return OK;
        },
        GetNumberOfSwapChains:()=>1,
        Reset:(s,o,pp)=>{
            if(!pp)return INVALIDCALL;check(pp,56);
            const w=u32(pp),h=u32(pp+4);
            if(w&&h){o.data.width=w;o.data.height=h;displayW=w;displayH=h;stats.backbuffer=[w,h]}
            o.data.format=u32(pp+8)||o.data.format;o.data.autoDepth=!!u32(pp+36);
            o.data.rt.fill(0);o.data.depth=0;return OK;
        },
        Present:(s,o,src,dst,wnd,dirty)=>{frameNo++;ctx.clock?.present();renderer?.present();return OK},
        GetBackBuffer:(s,o,swap,bb,type,out)=>{
            if(!out)return INVALIDCALL;
            const obj=o.data.getBackbuffer();addref(obj);put(check(out,4,2),obj);return OK;
        },
        GetRasterStatus:(s,o,i,out)=>{if(out){check(out,8,2);put(out,0);put(out+4,0)}return OK},
        SetDialogBoxMode:()=>OK,
        SetGammaRamp:()=>{}, GetGammaRamp:(s,o,i,p)=>{if(p){check(p,1536,2);byte.fill(0,p,p+1536)}},
        CreateTexture:(s,o,w,hh,levels,usage,fmt,pool,out,shared)=>{
            if(!out)return INVALIDCALL;
            const t=makeTexture(s,w,hh,levels,usage,fmt,pool,'texture');
            if(!t)return OUTOFMEMORY;put(check(out,4,2),t);return OK;
        },
        CreateVolumeTexture:(s,o,w,hh,d,levels,usage,fmt,pool,out,shared)=>{
            if(!out)return INVALIDCALL;
            const t=makeTexture(s,w,hh,levels,usage,fmt,pool,'volume',{d,comType:'IDirect3DVolumeTexture9'});
            if(!t)return OUTOFMEMORY;put(check(out,4,2),t);return OK;
        },
        CreateCubeTexture:(s,o,edge,levels,usage,fmt,pool,out,shared)=>{
            if(!out)return INVALIDCALL;
            const t=makeTexture(s,edge,edge,levels,usage,fmt,pool,'cube',{comType:'IDirect3DCubeTexture9'});
            if(!t)return OUTOFMEMORY;put(check(out,4,2),t);return OK;
        },
        CreateVertexBuffer:(s,o,len,usage,fvf,pool,out,shared)=>{
            if(!out)return INVALIDCALL;
            const data={device:s,kind:'vb',len,usage,usage2:usage,fvf,pool,backing:0};
            data.free=()=>{if(data.backing)release(heap,0,data.backing)};
            const v=newCom('IDirect3DVertexBuffer9',data);
            if(!v)return OUTOFMEMORY;put(check(out,4,2),v);return OK;
        },
        CreateIndexBuffer:(s,o,len,usage,fmt,pool,out,shared)=>{
            if(!out)return INVALIDCALL;
            const data={device:s,kind:'ib',len,usage,fmt,pool,backing:0};
            data.free=()=>{if(data.backing)release(heap,0,data.backing)};
            const v=newCom('IDirect3DIndexBuffer9',data);
            if(!v)return OUTOFMEMORY;put(check(out,4,2),v);return OK;
        },
        CreateRenderTarget:(s,o,w,hh,fmt,ms,mq,lockable,out,shared)=>{
            if(!out||!w||!hh)return INVALIDCALL;
            const data={device:s,kind:'target',w,h:hh,levels:1,format:fmt,usage:1,pool:0,ms:ms||0,msq:mq||0,free:freeTexture};
            const surf=newCom('IDirect3DSurface9',data);
            if(!surf)return OUTOFMEMORY;put(check(out,4,2),surf);return OK;
        },
        CreateDepthStencilSurface:(s,o,w,hh,fmt,ms,mq,discard,out,shared)=>{
            if(!out||!w||!hh)return INVALIDCALL;
            const data={device:s,kind:'depth',w,h:hh,levels:1,format:fmt,usage:1,pool:0,ms:ms||0,msq:mq||0,free:freeTexture};
            const surf=newCom('IDirect3DSurface9',data);
            if(!surf)return OUTOFMEMORY;put(check(out,4,2),surf);return OK;
        },
        UpdateSurface:()=>OK, UpdateTexture:()=>OK, GetRenderTargetData:()=>OK, GetFrontBufferData:()=>OK,
        StretchRect:(s,o,src,srect,dst,drect,filter)=>{
            const rect=p=>p?Array.from(new Int32Array(byte.buffer,check(p,16),4)):null;
            renderer?.stretch(src,rect(srect),dst,rect(drect),filter);return OK;
        },
        ColorFill:(s,o,surface,rect,color)=>{if(!rect)renderer?.fill(surface,color);return OK},
        CreateOffscreenPlainSurface:(s,o,w,hh,fmt,pool,out,shared)=>{
            if(!out||!w||!hh)return INVALIDCALL;
            const data={device:s,kind:'offscreen',w,h:hh,levels:1,format:fmt,usage:0,pool:pool||0,free:freeTexture};
            const surf=newCom('IDirect3DSurface9',data);
            if(!surf)return OUTOFMEMORY;put(check(out,4,2),surf);return OK;
        },
        SetRenderTarget:(s,o,idx,surf)=>{
            if(idx>3)return INVALIDCALL;
            if(idx===0){
                if(!surf)return INVALIDCALL;
                addref(surf);
                if(o.data.rt[0])rel(o.data.rt[0]);
                o.data.rt[0]=surf;
                const sd=live.get(surf).data;
                o.data.viewport={x:0,y:0,w:sd.w,h:sd.h,minz:0,maxz:1};
            }else{
                if(surf){addref(surf)} if(o.data.rt[idx])rel(o.data.rt[idx]); o.data.rt[idx]=surf||0;
            }
            return OK;
        },
        GetRenderTarget:(s,o,idx,out)=>{
            if(!out)return INVALIDCALL;
            if(idx===0){
                const t=o.data.rt[0]||o.data.getBackbuffer();addref(t);put(check(out,4,2),t);return OK;
            }
            if(idx>3||!o.data.rt[idx]){put(check(out,4,2),0);return NOTFOUND}
            addref(o.data.rt[idx]);put(check(out,4,2),o.data.rt[idx]);return OK;
        },
        SetDepthStencilSurface:(s,o,surf)=>{
            if(o.data.depth)rel(o.data.depth);
            o.data.depth=surf||0;if(surf)addref(surf);return OK;
        },
        GetDepthStencilSurface:(s,o,out)=>{
            if(!out)return INVALIDCALL;
            if(!o.data.depth){put(check(out,4,2),0);return NOTFOUND}
            addref(o.data.depth);put(check(out,4,2),o.data.depth);return OK;
        },
        BeginScene:(s,o)=>{o.data.inScene=true;return OK},
        EndScene:(s,o)=>{o.data.inScene=false;return OK},
        Clear:(s,o,count,rects,flags,color,z,stencil)=>{
            const depth=new Float32Array(new Uint32Array([z]).buffer)[0];
            o.data.lastClear={flags,color,depth,stencil};
            renderer?.clear(o.data,flags,color,depth,stencil);return OK;
        },
        SetTransform:(s,o,state,mat)=>{
            if(!mat)return INVALIDCALL;check(mat,64);
            const m=byte.slice(mat,mat+64);o.data.transforms.set(state>>>0,m);return OK;
        },
        GetTransform:(s,o,state,out)=>{
            if(!out)return INVALIDCALL;check(out,64,2);
            const m=o.data.transforms.get(state>>>0)||IDENTITY;byte.set(m,out);return OK;
        },
        MultiplyTransform:(s,o,state,mat)=>{
            if(!mat)return INVALIDCALL;check(mat,64);
            const a=o.data.transforms.get(state>>>0)||IDENTITY;
            const out=new Uint8Array(64),af=new Float32Array(a.buffer,a.byteOffset,16),bf=new Float32Array(byte.buffer,mat,16),of=new Float32Array(out.buffer);
            for(let r=0;r<4;r++)for(let c=0;c<4;c++){let v=0;for(let k=0;k<4;k++)v+=af[r*4+k]*bf[k*4+c];of[r*4+c]=v}
            o.data.transforms.set(state>>>0,out);return OK;
        },
        SetViewport:(s,o,p)=>{
            if(!p)return INVALIDCALL;check(p,24);
            o.data.viewport={x:u32(p),y:u32(p+4),w:u32(p+8),h:u32(p+12),minz:f32(p+16),maxz:f32(p+20)};return OK;
        },
        GetViewport:(s,o,p)=>{
            if(!p)return INVALIDCALL;check(p,24,2);
            const v=o.data.viewport||{x:0,y:0,w:o.data.width,h:o.data.height,minz:0,maxz:1};
            put(p,v.x);put(p+4,v.y);put(p+8,v.w);put(p+12,v.h);putF(p+16,v.minz);putF(p+20,v.maxz);return OK;
        },
        SetMaterial:(s,o,p)=>{if(!p)return INVALIDCALL;check(p,68);byte.set(byte.subarray(p,p+68),0);o.data.material=byte.slice(p,p+68);return OK},
        GetMaterial:(s,o,p)=>{if(!p)return INVALIDCALL;check(p,68,2);byte.set(o.data.material,p);return OK},
        SetLight:(s,o,i,p)=>{if(!p)return INVALIDCALL;check(p,104);o.data.lights.set(i>>>0,byte.slice(p,p+104));return OK},
        GetLight:(s,o,i,p)=>{if(!p)return INVALIDCALL;check(p,104,2);
            const l=o.data.lights.get(i>>>0);if(l)byte.set(l,p);else byte.fill(0,p,p+104);return OK},
        LightEnable:(s,o,i,en)=>{o.data.lightEnabled.set(i>>>0,!!en);return OK},
        GetLightEnable:(s,o,i,out)=>{w32(out,o.data.lightEnabled.get(i>>>0)?1:0);return OK},
        SetClipPlane:(s,o,i,p)=>{if(!p)return INVALIDCALL;check(p,16);o.data.clipPlanes.set(i>>>0,byte.slice(p,p+16));return OK},
        GetClipPlane:(s,o,i,p)=>{if(!p)return INVALIDCALL;check(p,16,2);
            const l=o.data.clipPlanes.get(i>>>0);if(l)byte.set(l,p);else byte.fill(0,p,p+16);return OK},
        SetRenderState:(s,o,state,value)=>{if(state<256)o.data.rs[state]=value>>>0;return OK},
        GetRenderState:(s,o,state,out)=>{w32(out,state<256?o.data.rs[state]:0);return OK},
        CreateStateBlock:(s,o,type,out)=>{
            if(!out)return INVALIDCALL;
            const sb=newCom('IDirect3DStateBlock9',{device:s,type,free:()=>{}});
            if(!sb)return OUTOFMEMORY;put(check(out,4,2),sb);return OK;
        },
        BeginStateBlock:()=>OK,
        EndStateBlock:(s,o,out)=>{
            if(!out)return INVALIDCALL;
            const sb=newCom('IDirect3DStateBlock9',{device:s,free:()=>{}});
            if(!sb)return OUTOFMEMORY;put(check(out,4,2),sb);return OK;
        },
        SetClipStatus:(s,o,p)=>{if(!p)return INVALIDCALL;check(p,12);const c=byte.slice(p,p+12);o.data.clipStatus=c;return OK},
        GetClipStatus:(s,o,p)=>{if(!p)return INVALIDCALL;check(p,12,2);if(o.data.clipStatus)byte.set(o.data.clipStatus,p);else byte.fill(0,p,p+12);return OK},
        GetTexture:(s,o,stage,out)=>{
            if((stage>=16&&(stage<257||stage>260))||!out)return INVALIDCALL;
            put(check(out,4,2),o.data.textures[stage]||0);return OK;
        },
        SetTexture:(s,o,stage,tex)=>{
            if(stage>=16&&(stage<257||stage>260))return INVALIDCALL;
            o.data.textures[stage]=tex>>>0;return OK;
        },
        GetTextureStageState:(s,o,stage,type,out)=>{w32(out,o.data.tss.get((stage<<8)|type)||0);return OK},
        SetTextureStageState:(s,o,stage,type,value)=>{if(stage<16)o.data.tss.set((stage<<8)|type,value>>>0);return OK},
        GetSamplerState:(s,o,stage,type,out)=>{w32(out,o.data.ss.get((stage<<8)|type)||0);return OK},
        SetSamplerState:(s,o,stage,type,value)=>{
            if(stage<16||(stage>=257&&stage<=260))o.data.ss.set((stage<<8)|type,value>>>0);
            if(stage<16&&type>=1&&type<=7&&type!==4){
                const shift=(type-1)*3;
                o.data.samplers[stage]=(o.data.samplers[stage]&~(7<<shift))|((value&7)<<shift);
            }
            return OK;
        },
        ValidateDevice:(s,o,out)=>{w32(out,1);return OK},
        SetPaletteEntries:()=>OK, GetPaletteEntries:()=>OK,
        SetCurrentTexturePalette:(s,o,p)=>{o.data.palette=p>>>0;return OK},
        GetCurrentTexturePalette:(s,o,out)=>{w32(out,o.data.palette);return OK},
        SetScissorRect:(s,o,p)=>{if(!p)return INVALIDCALL;check(p,16);o.data.scissor=byte.slice(p,p+16);return OK},
        GetScissorRect:(s,o,p)=>{if(!p)return INVALIDCALL;check(p,16,2);
            if(o.data.scissor)byte.set(o.data.scissor,p);else{put(p,0);put(p+4,0);put(p+8,o.data.width);put(p+12,o.data.height)}
            return OK},
        SetSoftwareVertexProcessing:()=>OK, GetSoftwareVertexProcessing:()=>0,
        SetNPatchMode:()=>OK, GetNPatchMode:()=>0,
        DrawPrimitive:()=>OK,
        DrawIndexedPrimitive:(s,o,type,base,min,nv,first,primitives)=>{
            renderer?.indexed(o.data,type,base|0,min,nv,first,primitives);
            return OK;
        },
        DrawPrimitiveUP:()=>OK, DrawIndexedPrimitiveUP:()=>OK, ProcessVertices:()=>OK,
        CreateVertexDeclaration:(s,o,pDecl,out)=>{
            if(!out)return INVALIDCALL;
            const vd=makeVdcl(s,pDecl);
            if(!vd)return INVALIDCALL;put(check(out,4,2),vd);return OK;
        },
        SetVertexDeclaration:(s,o,d)=>{o.data.vdecl=d>>>0;return OK},
        GetVertexDeclaration:(s,o,out)=>{w32(out,o.data.vdecl);return OK},
        SetFVF:(s,o,fvf)=>{o.data.fvf=fvf>>>0;return OK},
        GetFVF:(s,o,out)=>{w32(out,o.data.fvf);return OK},
        CreateVertexShader:(s,o,fn,out)=>{
            if(!out||!fn)return INVALIDCALL;
            const handle=nextVs++;vsDefs.set(handle,{device:s,ptr:fn>>>0});
            put(check(out,4,2),handle);return OK;
        },
        SetVertexShader:(s,o,h)=>{o.data.vs=h>>>0;return OK},
        GetVertexShader:(s,o,out)=>{w32(out,o.data.vs);return OK},
        SetVertexShaderConstantF:(s,o,start,data,count)=>{
            if(start+count>256)return INVALIDCALL;if(count){check(data,count*16);o.data.vsF.set(byte.subarray(data,data+count*16),start*16)}return OK;
        },
        GetVertexShaderConstantF:(s,o,start,out,count)=>{
            if(start+count>256)return INVALIDCALL;if(count){check(out,count*16,2);byte.set(o.data.vsF.subarray(start*16,start*16+count*16),out)}return OK;
        },
        SetVertexShaderConstantI:(s,o,start,data,count)=>{
            if(start+count>256)return INVALIDCALL;if(count){check(data,count*16);o.data.vsI.set(byte.subarray(data,data+count*16),start*16)}return OK;
        },
        GetVertexShaderConstantI:(s,o,start,out,count)=>{
            if(start+count>256)return INVALIDCALL;if(count){check(out,count*16,2);byte.set(o.data.vsI.subarray(start*16,start*16+count*16),out)}return OK;
        },
        SetVertexShaderConstantB:(s,o,start,data,count)=>{
            if(start+count>256)return INVALIDCALL;if(count){check(data,count*4);o.data.vsB.set(byte.subarray(data,data+count*4),start*4)}return OK;
        },
        GetVertexShaderConstantB:(s,o,start,out,count)=>{
            if(start+count>256)return INVALIDCALL;if(count){check(out,count*4,2);byte.set(o.data.vsB.subarray(start*4,start*4+count*4),out)}return OK;
        },
        SetStreamSource:(s,o,stream,vb,offset,stride)=>{
            if(stream>=16||stride>2048)return INVALIDCALL;
            o.data.streams[stream]={vb:vb>>>0,offset:offset>>>0,stride:stride>>>0};return OK;
        },
        GetStreamSource:(s,o,stream,outVB,outOff,outStride)=>{
            if(stream>=16)return INVALIDCALL;
            const st=o.data.streams[stream];
            if(outVB)put(check(outVB,4,2),st.vb);
            if(outOff)put(check(outOff,4,2),st.offset);
            if(outStride)put(check(outStride,4,2),st.stride);
            return OK;
        },
        SetStreamSourceFreq:(s,o,stream,freq)=>{if(stream>=16)return INVALIDCALL;o.data.streamFreq[stream]=freq>>>0;return OK},
        GetStreamSourceFreq:(s,o,stream,out)=>{if(stream>=16)return INVALIDCALL;w32(out,o.data.streamFreq[stream]);return OK},
        SetIndices:(s,o,ib)=>{o.data.indices=ib>>>0;return OK},
        GetIndices:(s,o,out)=>{w32(out,o.data.indices);return OK},
        CreatePixelShader:(s,o,fn,out)=>{
            if(!out||!fn)return INVALIDCALL;
            const handle=nextPs++;psDefs.set(handle,{device:s,ptr:fn>>>0});
            put(check(out,4,2),handle);return OK;
        },
        SetPixelShader:(s,o,h)=>{o.data.ps=h>>>0;return OK},
        GetPixelShader:(s,o,out)=>{w32(out,o.data.ps);return OK},
        SetPixelShaderConstantF:(s,o,start,data,count)=>{
            if(start+count>256)return INVALIDCALL;if(count){check(data,count*16);o.data.psF.set(byte.subarray(data,data+count*16),start*16)}return OK;
        },
        GetPixelShaderConstantF:(s,o,start,out,count)=>{
            if(start+count>256)return INVALIDCALL;if(count){check(out,count*16,2);byte.set(o.data.psF.subarray(start*16,start*16+count*16),out)}return OK;
        },
        SetPixelShaderConstantI:(s,o,start,data,count)=>{
            if(start+count>256)return INVALIDCALL;if(count){check(data,count*16);o.data.psI.set(byte.subarray(data,data+count*16),start*16)}return OK;
        },
        GetPixelShaderConstantI:(s,o,start,out,count)=>{
            if(start+count>256)return INVALIDCALL;if(count){check(out,count*16,2);byte.set(o.data.psI.subarray(start*16,start*16+count*16),out)}return OK;
        },
        SetPixelShaderConstantB:(s,o,start,data,count)=>{
            if(start+count>256)return INVALIDCALL;if(count){check(data,count*4);o.data.psB.set(byte.subarray(data,data+count*4),start*4)}return OK;
        },
        GetPixelShaderConstantB:(s,o,start,out,count)=>{
            if(start+count>256)return INVALIDCALL;if(count){check(out,count*4,2);byte.set(o.data.psB.subarray(start*4,start*4+count*4),out)}return OK;
        },
        DrawRectPatch:()=>OK, DrawTriPatch:()=>OK, DeletePatch:()=>OK,
        CreateQuery:(s,o,type,out)=>{
            if(!out)return INVALIDCALL;
            const q=newCom('IDirect3DQuery9',{device:s,qtype:type,free:()=>{}});
            if(!q)return OUTOFMEMORY;put(check(out,4,2),q);return OK;
        },
    };
    // resource state initializers and cleanup for device
    const deviceData=new Map();
    function onDeviceFree(s,o){
        if(o.data.rt)for(const t of o.data.rt)if(t)rel(t);
        if(o.data.depth)rel(o.data.depth);
        if(o.data.backbuffer)rel(o.data.backbuffer);
        if(o.data.swapchain)rel(o.data.swapchain);
    }
    h('IDirect3DDevice9',devHandlers);

    // ---- IDirect3D9 ----
    h('IDirect3D9',{
        QueryInterface:null,
        RegisterSoftwareDevice:()=>OK,
        GetAdapterCount:()=>1,
        GetAdapterIdentifier:(s,o,adapter,flags,p)=>{
            if(!p)return INVALIDCALL;
            check(p,0x44c,2);byte.fill(0,p,p+0x44c);
            const drv='DriverSF WebAssembly';for(let i=0;i<drv.length;i++)byte[p+i]=drv.charCodeAt(i);
            const desc='WebGPU D3D9';for(let i=0;i<desc.length;i++)byte[p+512+i]=desc.charCodeAt(i);
            put(p+1056,0x10de);put(p+1060,1);put(p+1064,0x10de);put(p+1068,0x0400);
            return OK;
        },
        GetAdapterModeCount:()=>1,
        EnumAdapterModes:(s,o,adapter,fmt,mode,p)=>{
            if(mode!==0)return INVALIDCALL;
            if(p){check(p,16,2);put(p,displayW);put(p+4,displayH);put(p+8,60);put(p+12,22)}
            return OK;
        },
        GetAdapterDisplayMode:(s,o,adapter,p)=>{
            if(!p)return INVALIDCALL;check(p,16,2);
            put(p,displayW);put(p+4,displayH);put(p+8,60);put(p+12,displayFmt);return OK;
        },
        CheckDeviceType:()=>OK,
        CheckDeviceFormat:()=>OK,
        CheckDeviceMultiSampleType:(s,o,a,t,f,win,ms,ql)=>{w32(ql,1);return OK},
        CheckDepthStencilMatch:()=>OK,
        CheckDeviceFormatConversion:()=>OK,
        GetDeviceCaps:(s,o,a,t,p)=>{if(!p)return INVALIDCALL;check(p,304,2);byte.set(CAPS,p);return OK},
        GetAdapterMonitor:()=>1,
        CreateDevice:(s,o,adapter,devtype,hwnd,flags,pp,out)=>{
            if(!out||!pp)return INVALIDCALL;
            check(pp,56);
            const w=u32(pp)||displayW,h=u32(pp+4)||displayH,f=u32(pp+8)||22;
            const windowed=u32(pp+32),autoDepth=!!u32(pp+36),depthFmt=u32(pp+40);
            displayW=w;displayH=h;stats.backbuffer=[w,h];
            const data=deviceDefaults(0,s,w,h,f,hwnd,flags,autoDepth,depthFmt);
            const dev=newCom('IDirect3DDevice9',data);if(!dev)return OUTOFMEMORY;
            data.getBackbuffer=function(){
                if(!this.backbuffer){
                    const surfData={device:dev,kind:'backbuffer',w:this.width,h:this.height,levels:1,format:this.format,usage:0,pool:0,free:()=>{}};
                    this.backbuffer=newCom('IDirect3DSurface9',surfData);
                }
                return this.backbuffer;
            };
            const devData=live.get(dev).data;
            if(!devData.getBackbuffer)devData.getBackbuffer=deviceDefaults.call(null,0,s,w,h,f,hwnd,flags,autoDepth,depthFmt).getBackbuffer;
            devData.getBackbuffer=function(){
                if(!this.backbuffer){
                    const surfData={device:dev,kind:'backbuffer',w:this.width,h:this.height,levels:1,format:this.format,usage:0,pool:0,free:()=>{}};
                    this.backbuffer=newCom('IDirect3DSurface9',surfData);
                }
                return this.backbuffer;
            };
            // device owns the initial backbuffer reference
            const bb=devData.getBackbuffer();
            devData.backbuffer=bb;
            globalDevice=dev;
            put(check(out,4,2),dev);
            return OK;
        },
    });

    // ---- D3DX constant table / effect ----
    function parseCtab(code,out){
        if(!out||!code)return INVALIDCALL;
        put(check(out,4,2),0);
        for(let p=code+4,steps=0;steps<4096;steps++){
            check(p,8);
            const tok=u32(p);
            if((tok&0xffff)!==0xfffe)break;
            if(u32(p+4)===0x42415443){
                // The CTAB header's Size field excludes the records and strings.
                const size=((tok>>>16&0x7fff)-1)*4,base=p+8;
                if(size<28)return E_FAIL;
                check(base,size);
                if(u32(base+16)+20*u32(base+12)>size)return E_FAIL;
                const ct=newCom('ID3DXConstantTable',{base,size});
                if(!ct)return OUTOFMEMORY;put(out,ct);return OK;
            }
            p+=4*(1+(tok>>>16));
        }
        return E_FAIL;
    }
    function ctBase(o){return o.data.base}
    function ctInfoAt(o,p){
        const base=ctBase(o);
        const nameOff=u32(p),r1=u32(p+4),r2=u32(p+8),typeOff=u32(p+12),defOff=u32(p+16);
        const typeAddr=base+typeOff;
        // bounds guard against table size if present
        const size=o.data.size;
        if(nameOff>=size||typeOff+16>size||defOff>=size)return null;
        return {nameOff,r1,r2,typeAddr,defOff};
    }
    h('ID3DXConstantTable',{
        GetBufferPointer:(s,o)=>ctBase(o),
        GetBufferSize:(s,o)=>o.data.size,
        GetDesc:(s,o,p)=>{
            if(!p)return INVALIDARG||E_INVALIDARG;
            check(p,12,2);const b=ctBase(o);
            put(p,(b+u32(b+4))>>>0);put(p+4,u32(b+8));put(p+8,u32(b+12));return OK;
        },
        GetConstantDesc:(s,o,handle,pDesc,pCount)=>{
            if(!handle||!pDesc)return INVALIDCALL;
            const b=ctBase(o),info=ctInfoAt(o,handle);
            if(!info)return INVALIDCALL;
            check(pDesc,48,2);
            const t=info.typeAddr;
            const cls=dv.getUint16(t,true),typ=dv.getUint16(t+2,true),rows=dv.getUint16(t+4,true),
                  cols=dv.getUint16(t+6,true),elems=dv.getUint16(t+8,true),members=dv.getUint16(t+10,true);
            put(pDesc,(b+info.nameOff)>>>0);
            put(pDesc+4,info.r1&0xffff);put(pDesc+8,info.r1>>>16);
            put(pDesc+12,info.r2&0xffff);
            put(pDesc+16,cls);put(pDesc+20,typ);put(pDesc+24,rows);put(pDesc+28,cols);put(pDesc+32,elems);put(pDesc+36,members);
            put(pDesc+40,4*rows*cols*elems);
            put(pDesc+44,info.defOff?(b+info.defOff)>>>0:0);
            if(pCount)put(check(pCount,4,2),1);
            return OK;
        },
        GetSamplerIndex:()=>0,
        GetConstant:(s,o,parent,index)=>{
            const b=ctBase(o),n=u32(b+12);
            if(index>=n)return 0;
            return (b+u32(b+16)+20*index)>>>0;
        },
        GetConstantByName:(s,o,parent,name)=>{
            if(!name)return 0;
            const b=ctBase(o),n=u32(b+12),ci=b+u32(b+16),want=cstr(name);
            for(let i=0;i<n;i++){
                const rec=ci+20*i,nameOff=u32(rec);
                let s2=b+nameOff;let str='';
                for(let j=0;j<4096;j++){const c=byte[s2+j];if(!c)break;str+=String.fromCharCode(c)}
                if(str===want)return (rec)>>>0;
            }
            return 0;
        },
        GetConstantElement:(s,o,h,idx)=>idx===0?h:0,
        SetDefaults:()=>OK,
        SetValue:()=>OK,SetBool:()=>OK,SetBoolArray:()=>OK,SetInt:()=>OK,SetIntArray:()=>OK,
        SetFloat:()=>OK,SetFloatArray:()=>OK,SetVector:()=>OK,SetVectorArray:()=>OK,
        SetMatrix:()=>OK,SetMatrixArray:()=>OK,SetMatrixPointerArray:()=>OK,
        SetMatrixTranspose:()=>OK,SetMatrixTransposeArray:()=>OK,SetMatrixTransposePointerArray:()=>OK,
    });
    const INVALIDARG=0x80070057;
    const fxHandles=new Map(); // param handle -> {fx, param}
    function paramDescToMem(p,addr){
        check(addr,44,2);
        put(addr,p.namePtr);put(addr+4,p.semantic||0);put(addr+8,p.cls);put(addr+12,p.type);
        put(addr+16,p.rows);put(addr+20,p.cols);put(addr+24,p.elements);put(addr+28,p.annotations);
        put(addr+32,p.members);put(addr+36,p.flags);put(addr+40,p.bytes);
    }
    function fxParamFromHandle(h){return fxHandles.get(h>>>0)||null}
    function fxParse(fx,src,size){
        fx.length=size;
        if(size<24)return;
        if(dv.getUint32(src,true)!==0xfeff0901)return;
        const base=src+8,len=size-8;
        const hdr=u32(src+4);
        if(hdr>len-16)return;
        const n=u32(base+hdr);
        if(!n||n>512)return;
        let off=hdr+16;
        for(let i=0;i<n;i++){
            if(off>len-16)return;
            const rec=base+off;
            const rec0=u32(rec),rec1=u32(rec+4),rec2=u32(rec+8),rec3=u32(rec+12);
            if(rec0>len-28||rec1>len-4||rec3>512)return;
            off+=16+8*rec3;
            const d=base+rec0;
            const d0=u32(d),d1=u32(d+4),d2=u32(d+8),d3=u32(d+12),d4=u32(d+16),d5=u32(d+20),d6=u32(d+24);
            if(!d2||d2>=len-4||d3>=len-4)return;
            const rows=d1<4?d6:1,cols=d1<4?d5:1;
            if(rows>4||cols>4||d4>4096)return;
            const bytes=4*rows*cols*(d4||1);
            if(!bytes||bytes>len-rec1)return;
            const name=bstr(base+d2+4,Math.min(len-(d2+4),4096));
            if(name===null)return;
            const value=new Uint8Array(bytes);
            if(d1<4&&rec1+bytes<=len)value.set(byte.subarray(base+rec1,base+rec1+bytes));
            const namePtr=allocStr(name);
            const handle=alloc(heap,8,4);
            const p={name,namePtr,semantic:0,cls:d1,type:d0,rows,cols,elements:d4,annotations:rec3,
                     members:d1===5?d5:0,flags:rec2,bytes,value};
            fx.params.push(p);fxHandles.set(handle,{fx,param:p});
            // remember the handle on the param
            p.handle=handle;
        }
        fx.byName=new Map(fx.params.map(p=>[p.name,p]));
    }
    function fxParseShaders(fx,src,size){
        const words=Math.floor(size/4);
        for(let i=3;i+2<words;i++){
            const pa=src+4*i;
            const pm1=u32(pa-4),p1=u32(pa+4),p0=u32(pa);
            if((p1&0xffff)!==0xfffe||!pm1||pm1>size-i*4)continue;
            if((p0===0xfffe0300&&!fx.vs)||(p0===0xffff0300&&!fx.ps)){
                const copy=alloc(heap,8,pm1);
                if(!copy)continue;
                byte.set(byte.subarray(pa,pa+pm1),copy);
                if(p0===0xfffe0300){fx.vs=copy;fx.vsBytes=pm1}else{fx.ps=copy;fx.psBytes=pm1}
            }
        }
    }
    function fxWrite(p,bytes){
        if(bytes>p.bytes)bytes=p.bytes;
        return {p,bytes};
    }
    function fxSet(handle,data,bytes){
        const r=fxParamFromHandle(handle);if(!r)return INVALIDCALL;
        const p=r.param;let n=bytes>p.bytes?p.bytes:bytes;
        if(n&&data){check(data,n);p.value.set(byte.subarray(data,data+n))}
        return OK;
    }
    function fxWriteScalar(handle,v){
        const r=fxParamFromHandle(handle);if(!r)return INVALIDCALL;
        const p=r.param;if(p.bytes>=4){p.value[0]=v&255;p.value[1]=(v>>>8)&255;p.value[2]=(v>>>16)&255;p.value[3]=(v>>>24)&255}
        return OK;
    }
    function fxSetMatrix(handle,data,count,transpose){
        const r=fxParamFromHandle(handle);if(!r)return INVALIDCALL;
        if(!data)return INVALIDCALL;
        const p=r.param;const n=Math.min(count,Math.floor(p.bytes/64));
        for(let m=0;m<n;m++){
            check(data+m*64,64);
            if(transpose){
                for(let rr=0;rr<4;rr++)for(let cc=0;cc<4;cc++)dv.setFloat32(m*64+cc*16+rr*4,f32(data+m*64+rr*16+cc*4),true);
            }else p.value.set(byte.subarray(data+m*64,data+m*64+64),m*64);
        }
        return OK;
    }
    h('ID3DXEffect',{
        GetDesc:(s,o,p)=>{if(!p)return INVALIDCALL;check(p,16,2);put(p,0);put(p+4,o.data.params.length);put(p+8,1);put(p+12,0);return OK},
        GetParameterDesc:(s,o,handle,p)=>{
            if(!handle||!p)return INVALIDCALL;const r=fxParamFromHandle(handle);if(!r)return INVALIDCALL;
            paramDescToMem(r.param,p);return OK;
        },
        GetTechniqueDesc:(s,o,tech,p)=>{if(!p)return INVALIDCALL;check(p,12,2);put(p,0);put(p+4,1);put(p+8,0);return OK},
        GetPassDesc:(s,o,pass,p)=>{
            if(!pass||!p)return INVALIDCALL;
            check(p,16,2);put(p,0);put(p+4,0);put(p+8,o.data.vs||0);put(p+12,o.data.ps||0);
            return (o.data.vs&&o.data.ps)?OK:E_FAIL;
        },
        GetFunctionDesc:()=>INVALIDCALL,
        GetParameter:(s,o,parent,index)=>{
            if(parent||index>=o.data.params.length)return 0;
            return o.data.params[index].handle||0;
        },
        GetParameterByName:(s,o,parent,name)=>{
            if(parent||!name)return 0;
            const p=o.data.byName.get(cstr(name));return p?p.handle||0:0;
        },
        GetParameterBySemantic:()=>0,GetParameterElement:()=>0,
        GetTechnique:(s,o,index)=>index===0?s:0,
        GetTechniqueByName:(s,o,name)=>s,
        GetPass:(s,o,tech,index)=>index===0?s:0,
        GetPassByName:(s,o,tech,name)=>s,
        GetFunction:()=>0,GetFunctionByName:()=>0,GetAnnotation:()=>0,GetAnnotationByName:()=>0,
        SetValue:(s,o,handle,data,bytes)=>fxSet(handle,data,bytes),
        GetValue:(s,o,handle,data,bytes)=>{
            const r=fxParamFromHandle(handle);if(!r||!data)return INVALIDCALL;
            const p=r.param;const n=Math.min(bytes,p.bytes);check(data,n,2);byte.set(p.value.subarray(0,n),data);return OK;
        },
        SetBool:(s,o,handle,v)=>fxWriteScalar(handle,v),
        GetBool:(s,o,handle,out)=>{const r=fxParamFromHandle(handle);if(!r)return INVALIDCALL;w32(out,r.param.value[0]);return OK},
        SetBoolArray:(s,o,handle,data,count)=>fxSet(handle,data,count*4),
        GetBoolArray:(s,o,handle,out,count)=>{
            const r=fxParamFromHandle(handle);if(!r||!out)return INVALIDCALL;
            const n=Math.min(count,Math.floor(r.param.bytes/4));check(out,n*4,2);
            for(let i=0;i<n;i++)put(out+4*i,r.param.value[i*4]|(r.param.value[i*4+1]<<8)|(r.param.value[i*4+2]<<16)|(r.param.value[i*4+3]<<24));
            return OK;
        },
        SetInt:(s,o,handle,v)=>fxWriteScalar(handle,v),
        GetInt:(s,o,handle,out)=>handlers.get('ID3DXEffect').GetValue(s,o,handle,out,4),
        SetIntArray:(s,o,handle,data,count)=>fxSet(handle,data,count*4),
        GetIntArray:(s,o,handle,out,count)=>handlers.get('ID3DXEffect').GetValue(s,o,handle,out,count*4),
        SetFloat:(s,o,handle,v)=>fxWriteScalar(handle,v),
        GetFloat:(s,o,handle,out)=>{
            const r=fxParamFromHandle(handle);if(!r||!out)return INVALIDCALL;
            dv.setFloat32(check(out,4,2),new Float32Array(r.param.value.buffer,r.param.value.byteOffset,1)[0],true);return OK;
        },
        SetFloatArray:(s,o,handle,data,count)=>fxSet(handle,data,count*4),
        GetFloatArray:(s,o,handle,out,count)=>{
            const r=fxParamFromHandle(handle);if(!r||!out)return INVALIDCALL;
            const n=Math.min(count,Math.floor(r.param.bytes/4));check(out,n*4,2);byte.set(r.param.value.subarray(0,n*4),out);return OK;
        },
        SetVector:(s,o,handle,data)=>fxSet(handle,data,16),
        GetVector:(s,o,handle,out)=>handlers.get('ID3DXEffect').GetValue(s,o,handle,out,16),
        SetVectorArray:(s,o,handle,data,count)=>fxSet(handle,data,count*16),
        GetVectorArray:(s,o,handle,out,count)=>handlers.get('ID3DXEffect').GetValue(s,o,handle,out,count*16),
        SetMatrix:(s,o,handle,data)=>fxSetMatrix(handle,data,1,false),
        GetMatrix:(s,o,handle,out)=>handlers.get('ID3DXEffect').GetValue(s,o,handle,out,64),
        SetMatrixArray:(s,o,handle,data,count)=>fxSetMatrix(handle,data,count,false),
        GetMatrixArray:(s,o,handle,out,count)=>handlers.get('ID3DXEffect').GetValue(s,o,handle,out,count*64),
        SetMatrixPointerArray:()=>OK,GetMatrixPointerArray:()=>INVALIDCALL,
        SetMatrixTranspose:(s,o,handle,data)=>fxSetMatrix(handle,data,1,true),
        GetMatrixTranspose:()=>INVALIDCALL,
        SetMatrixTransposeArray:(s,o,handle,data,count)=>fxSetMatrix(handle,data,count,true),
        GetMatrixTransposeArray:()=>INVALIDCALL,SetMatrixTransposePointerArray:()=>OK,GetMatrixTransposePointerArray:()=>INVALIDCALL,
        SetString:(s,o,handle,str)=>OK,
        GetString:(s,o,handle,out)=>INVALIDCALL,
        SetTexture:(s,o,handle,tex)=>fxWriteScalar(handle,tex),
        GetTexture:(s,o,handle,out)=>{const r=fxParamFromHandle(handle);if(!r)return INVALIDCALL;w32(out,r.param.value[0]|(r.param.value[1]<<8)|(r.param.value[2]<<16)|(r.param.value[3]<<24));return OK},
        GetPixelShader:(s,o,handle,out)=>{w32(out,o.data.ps||0);return OK},
        GetVertexShader:(s,o,handle,out)=>{w32(out,o.data.vs||0);return OK},
        SetArrayRange:()=>OK,
        GetPool:(s,o,out)=>{w32(out,0);return OK},
        SetTechnique:(s,o,t)=>{o.data.tech=t>>>0;return OK},
        GetCurrentTechnique:(s,o)=>o.data.tech||0,
        ValidateTechnique:()=>OK,
        FindNextValidTechnique:(s,o,prev,out)=>{
            if(!out)return E_INVALIDARG;
            put(check(out,4,2),prev?0:s);return prev?INVALIDCALL:OK;
        },
        IsParameterUsed:()=>0,
        Begin:(s,o,passes,flags)=>{if(passes)put(check(passes,4,2),1);const dev=o.data.device;const d=live.get(dev);if(d)d.data.activeEffect=s;return OK},
        BeginPass:()=>OK, CommitChanges:()=>OK, EndPass:()=>OK, End:()=>OK,
        GetDevice:(s,o,out)=>{if(!out)return INVALIDCALL;put(check(out,4,2),o.data.device);addref(o.data.device);return OK},
        OnLostDevice:()=>OK, OnResetDevice:()=>OK,
        SetStateManager:(s,o,m)=>{o.data.manager=m>>>0;return OK},
        GetStateManager:(s,o,out)=>{w32(out,o.data.manager||0);return OK},
        BeginParameterBlock:()=>OK, EndParameterBlock:()=>0, ApplyParameterBlock:()=>OK, DeleteParameterBlock:()=>OK,
        CloneEffect:()=>E_FAIL, SetRawValue:()=>OK,
    });
    services.set('d3dx9_36.dll!D3DXGetShaderConstantTable',{n:2,fn:(code,out)=>parseCtab(code,out)});
    services.set('d3dx9_36.dll!D3DXCreateEffect',{n:9,fn:(device,src,sl,defs,inc,flags,pool,outEff,outErr)=>{
        if(outErr)put(check(outErr,4,2),0);
        if(!outEff||!src||!sl)return E_INVALIDARG;
        put(check(outEff,4,2),0);
        const data={device:device>>>0,params:[],vs:0,ps:0,vsBytes:0,psBytes:0,tech:0,manager:0,length:sl};
        const fxObj=newCom('ID3DXEffect',data);
        if(!fxObj)return OUTOFMEMORY;
        fxParse(data,src,sl);
        fxParseShaders(data,src,sl);
        put(outEff,fxObj);return OK;
    }});
    services.set('d3dx9_36.dll!D3DXCreateTexture',{n:8,fn:(device,w,hh,mips,usage,fmt,pool,out)=>{
        if(!out||!w||!hh)return INVALIDCALL;
        put(check(out,4,2),0);
        const t=makeTexture(device,w,hh,mips,usage,fmt,pool,'texture');
        if(!t)return OUTOFMEMORY;put(out,t);return OK;
    }});
    function ddsTexture(device,data,size,out,comType,extra){
        if(!out)return INVALIDCALL;
        put(check(out,4,2),0);
        if(!data||size<128||!size||size>(128<<20))return INVALIDCALL;
        check(data,128);
        const magic=u32(data),hsize=u32(data+4),flags=u32(data+8),height=u32(data+12),
              width=u32(data+16),mips=u32(data+28),pfsize=u32(data+76);
        if(magic!==0x20534444||hsize!==124||pfsize!==32||!height||!width)return INVALIDCALL;
        check(data,size);
        const fmt=u32(data+84);
        const t=makeTexture(device,width,height,mips,0,fmt,0,'texture',{comType,dds:{bytes:byte.slice(data,data+size),...extra}});
        if(!t)return OUTOFMEMORY;put(out,t);return OK;
    }
    services.set('d3dx9_36.dll!D3DXCreateCubeTextureFromFileInMemoryEx',{n:14,fn:(device,data,size,edge,mips,usage,fmt,pool,filter,mipfilter,ck,rect,pal,out)=>
        ddsTexture(device,data,size,out,'IDirect3DCubeTexture9',{edge})});
    services.set('d3dx9_36.dll!D3DXCreateVolumeTextureFromFileInMemoryEx',{n:16,fn:(device,data,size,w,hh,d,mips,usage,fmt,pool,filter,mipfilter,ck,box,pal,out)=>
        ddsTexture(device,data,size,out,'IDirect3DVolumeTexture9',{w,hh,d})});
    services.set('d3dx9_36.dll!D3DXSaveSurfaceToFileA',{n:5,fn:()=>OK});
    services.set('d3d9.dll!Direct3DCreate9',{n:1,fn:sdk=>{
        const d3d=newCom('IDirect3D9',{});return d3d;
    }});
    services.set('d3d9.dll!D3DPERF_BeginEvent',{n:2,fn:()=>0});
    services.set('d3d9.dll!D3DPERF_EndEvent',{n:0,fn:()=>0});
    function video(w,h,bytes,changed){
        for(const plane of changed){
            const b=planes.get(plane.p);
            if(b)b.revision++;
        }
    }
    return {objects:live,stats,video,attach(r){renderer=r}};
}
