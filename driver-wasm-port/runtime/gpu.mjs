import {translate,uniforms} from './sm3.mjs';

// Record graphics commands while the buffers and effect parameters are live.
// Guest surfaces persist across host canvas acquisitions.
export async function createRenderer(canvas,cpu){
    let adapter=await navigator.gpu?.requestAdapter();
    if(!adapter)throw Error('No WebGPU adapter');
    // Hybrid laptops can expose NVIDIA as default, which fails surface imports here.
    if(adapter.info.vendor==='nvidia'){
        const low=await navigator.gpu.requestAdapter({powerPreference:'low-power'});
        if(low?.info.vendor==='intel')adapter=low;
    }
    const bc=adapter.features.has('texture-compression-bc'),float32=adapter.features.has('float32-filterable');
    const features=[];if(bc)features.push('texture-compression-bc');if(float32)features.push('float32-filterable');
    const device=await adapter.requestDevice({requiredFeatures:features});
    const context=canvas.getContext?.('webgpu'),format=context?navigator.gpu.getPreferredCanvasFormat():'rgba8unorm';
    context?.configure({device,format,alphaMode:'opaque'});
    const {width,height}=canvas;
    const fullSize=new URL(location.href).searchParams.has('fullSize');
    const stride=Math.ceil(width*4/256)*256;
    // The hybrid GPU compositor can accept a submission but leave a transferred
    // canvas transparent. Keep rendering on WebGPU and copy the finished image
    // to a local DOM canvas via a bounded pool of transferable buffers.
    const imageOut=context?null:device.createTexture({format,size:[width,height],
        usage:GPUTextureUsage.RENDER_ATTACHMENT|GPUTextureUsage.COPY_SRC});
    const pending=new Set(),free=[],staging=[];
    if(!context)for(let i=0;i<3;i++){
        free.push(new ArrayBuffer(width*4*height));
        staging.push(device.createBuffer({size:stride*height,usage:GPUBufferUsage.COPY_DST|GPUBufferUsage.MAP_READ}));
    }
    function recycle(bytes){free.push(bytes)}
    async function display(buffer,pixels,scene){
        try{
            await buffer.mapAsync(GPUMapMode.READ);
            const bytes=new Uint8Array(buffer.getMappedRange()),dest=new Uint8Array(pixels);
            if(stride===4*width)dest.set(bytes);
            else for(let y=0;y<height;y++)dest.set(bytes.subarray(y*stride,y*stride+4*width),4*width*y);
            buffer.unmap();
            postMessage({pixels,scene},[pixels]);stats.delivered++;
        }catch(e){stats.error??=String(e)}
        finally{staging.push(buffer)}
    }
    const stats={adapter:adapter.info.vendor+' '+adapter.info.architecture,submissions:0,
        bindCreates:0,bindReuses:0,uniformBytes:0,
        submitMs:0,completed:0,moviePresents:0,indexed:0,programs:0,skipped:0,uploaded:0,worldDraws:0,worldPresents:0,delivered:0,dropped:0,blits:0,missingTextures:0,missingReasons:{},unsupported:{}};
    device.onuncapturederror=e=>{stats.error??=e.error.message};
    device.lost.then(info=>{stats.error=info.message||'Device lost'});
    const obj=p=>cpu.d3d9.objects.get(p)?.data;
    const sampler=device.createSampler({magFilter:'linear',minFilter:'linear'});
    const programs=new WeakMap(),textures=new WeakMap(),pipelines=new Map();
    const readShader=(fx,k)=>new Uint32Array(cpu.byte.buffer,fx[k],fx[k+'Bytes']/4);
    const formats=new Map([[21,'bgra8unorm'],[22,'bgra8unorm'],[28,'r8unorm'],[50,'r8unorm'],
        [32,'rgba8unorm'],[33,'rgba8unorm'],[34,'rg16unorm'],[36,'rgba16unorm'],
        [110,'rgba16snorm'],[111,'r16float'],[112,'rg16float'],[113,'rgba16float'],
        [114,'r32float'],[115,'rg32float'],[116,'rgba32float'],[117,'rg8snorm']]);
    if(bc){
        formats.set(0x31545844,'bc1-rgba-unorm');
        formats.set(0x33545844,'bc2-rgba-unorm');
        formats.set(0x35545844,'bc3-rgba-unorm');
    }
    const bpp=new Map([[21,4],[22,4],[28,1],[50,1],[32,4],[33,4],[34,4],[36,8],[110,8],[111,2],[112,4],[113,8],[114,4],[115,8],[116,16],[117,2]]);
    const samplers=new Map(),fallbacks=new Map();
    const depthCache=new WeakMap();
    const rgba=v=>[(v>>>16&255)/255,(v>>>8&255)/255,(v&255)/255,(v>>>24)/255];
    const skip=reason=>{
        stats.skipped++;
        stats.unsupported[reason]=(stats.unsupported[reason]||0)+1;
    };
    function getSampler(d,slot,nearest=false){
        const state=j=>d.ss.get(slot*256+j);
        const k=(state(1)||1)+8*(state(2)||1)+64*(state(3)||1)+512*(state(5)||1)+4096*(state(6)||1)+65536*nearest;
        if(samplers.has(k))return samplers.get(k);
        const addr=j=>state(j)===2?'mirror-repeat':state(j)>=3?'clamp-to-edge':'repeat';
        const result=device.createSampler({addressModeU:addr(1),addressModeV:addr(2),addressModeW:addr(3),
            magFilter:nearest||state(5)===1?'nearest':'linear',minFilter:nearest||state(6)===1?'nearest':'linear'});
        samplers.set(k,result);return result;
    }
    function missing(dim){
        stats.missingTextures++;
        if(!fallbacks.has(dim)){
            const layers=dim===3?6:1;
            const image=device.createTexture({dimension:dim===4?'3d':'2d',size:[1,1,layers],format:'rgba8unorm',
                usage:GPUTextureUsage.COPY_DST|GPUTextureUsage.TEXTURE_BINDING});
            device.queue.writeTexture({texture:image},new Uint8Array(layers*4).fill(255),{bytesPerRow:4,rowsPerImage:1},[1,1,layers]);
            fallbacks.set(dim,image.createView({dimension:dim===3?'cube':dim===4?'3d':'2d'}));
        }
        return fallbacks.get(dim);
    }
    function texture(t){
        if(!t||!t.w||!t.h)return;
        const fmt=formats.get(t.format);
        if(!fmt)return;
        const bc=fmt.startsWith('bc'),cube=t.shape==='cube'||t.comType==='IDirect3DCubeTexture9';
        const volume=t.shape==='volume'||t.comType==='IDirect3DVolumeTexture9';
        const depth=volume?Math.max(1,t.d||1):1;
        let record=textures.get(t);
        if(!record){
            if(bc&&(t.w%4||t.h%4))return;
            // The guest requires a 720p display mode. Scale only full-screen
            // render targets. Uploaded assets and movie textures stay native.
            const scaled=!fullSize&&!cube&&!volume&&!bc&&!t.dds&&!t.buffers?.size&&
                (t.kind==='backbuffer'||(t.usage&1))&&t.w===1280&&t.h===720;
            const scale=scaled?0.75:1;
            const image=device.createTexture({format:fmt,dimension:volume?'3d':'2d',size:[t.w*scale,t.h*scale,volume?depth:cube?6:1],
                usage:GPUTextureUsage.TEXTURE_BINDING|GPUTextureUsage.COPY_DST|
                    (bc?0:GPUTextureUsage.RENDER_ATTACHMENT|GPUTextureUsage.COPY_SRC)});
            record={image,scale,format:fmt,unfilterable:!float32&&/32float$/.test(fmt),
                view:image.createView({dimension:cube?'cube':volume?'3d':'2d'}),dim:cube?3:volume?4:2,versions:[],faces:[]};
            textures.set(t,record);
        }
        const dds=t.dds?.bytes;
        if(volume){
            if(!dds||record.versions[0]===0)return record;
            const bytesPerPixel=bpp.get(t.format);
            if(!bytesPerPixel)return;
            const pitch=t.w*bytesPerPixel,size=pitch*t.h*depth;
            const bytes=dds.subarray(128,128+size);
            if(bytes.length!==size)return;
            device.queue.writeTexture({texture:record.image},bytes,{bytesPerRow:pitch,rowsPerImage:t.h},[t.w,t.h,depth]);
            stats.uploaded+=size;record.versions[0]=0;return record;
        }
        for(let layer=0;layer<(cube?6:1);layer++){
            const source=t.buffers?.get(layer+':0');
            const revision=source?.revision??0;
            if((!source&&!dds)||record.versions[layer]===revision)continue;
            let bytes,pitch;
            if(source){
                bytes=cpu.byte.subarray(source.ptr,source.ptr+source.total);pitch=source.pitch;
            }else{
                const bytesPerBlock=bc?t.format===0x31545844?8:16:bpp.get(t.format);
                if(!bytesPerBlock)continue;
                const block=bc?4:1;
                pitch=Math.ceil(t.w/block)*bytesPerBlock;
                let faceSize=0;
                for(let mip=0;mip<Math.min(16,t.levels||1);mip++)
                    faceSize+=Math.ceil(Math.max(1,t.w>>mip)/block)*Math.ceil(Math.max(1,t.h>>mip)/block)*bytesPerBlock;
                const start=128+layer*faceSize;
                bytes=dds.subarray(start,start+pitch*Math.ceil(t.h/block));
                if(bytes.length!==pitch*Math.ceil(t.h/block))continue;
            }
            if(record.scale!==1)throw Error('Unexpected upload to a scaled render target');
            device.queue.writeTexture({texture:record.image,origin:[0,0,layer]},bytes,{bytesPerRow:pitch},[t.w,t.h]);
            stats.uploaded+=bytes.byteLength;record.versions[layer]=revision;
        }
        return record;
    }
    function surface(p){
        const s=obj(p),res=texture(s?.parent?obj(s.parent):s);
        if(!res||res.format.startsWith('bc')||s.level)return;
        if(res.dim===2)return res;
        return res.faces[s.face]??={image:res.image,format:res.format,
            view:res.image.createView({dimension:'2d',baseArrayLayer:s.face,arrayLayerCount:1})};
    }
    function depthFor(p,color){
        const t=obj(p);
        if(!t)return;
        let bySize=depthCache.get(t);
        if(!bySize)depthCache.set(t,bySize=new Map());
        const key=color.image.width*65536+color.image.height;
        if(!bySize.has(key)){
            const image=device.createTexture({size:[color.image.width,color.image.height],
                format:'depth24plus-stencil8',usage:GPUTextureUsage.RENDER_ATTACHMENT});
            bySize.set(key,image.createView());
        }
        return bySize.get(key);
    }
    let encoder,pass,target,depth,screen,movie=false,world=false,draws=0,finalTarget;
    function endPass(){if(pass)pass.end();pass=null}
    function begin(color,ds,flags=0,value=0,z=1,stencil=0){
        if(pass&&color===target&&depth===ds&&!flags)return pass;
        endPass();target=color;depth=ds;
        encoder??=device.createCommandEncoder();
        const desc={colorAttachments:[{view:color.view,loadOp:flags&1?'clear':'load',storeOp:'store',clearValue:rgba(value)}]};
        if(ds)desc.depthStencilAttachment={view:ds,depthLoadOp:flags&2?'clear':'load',depthStoreOp:'store',
            depthClearValue:Math.max(0,Math.min(1,z)),stencilLoadOp:flags&4?'clear':'load',stencilStoreOp:'store',stencilClearValue:stencil&255};
        pass=encoder.beginRenderPass(desc);return pass;
    }
    function clear(d,flags,value,z,stencil){
        const color=surface(d.rt[0]||d.backbuffer);
        if(color)begin(color,depthFor(d.depth,color),flags,value,z,stencil);
    }
    function fill(id,value){
        const t=surface(id);if(t)begin(t,null,1,value);
    }
    const copyModule=device.createShaderModule({code:`
        struct Vertex { @builtin(position) p:vec4f, @location(0) uv:vec2f };
        @group(0) @binding(0) var src:texture_2d<f32>;
        @group(0) @binding(1) var samp:sampler;
        @group(0) @binding(2) var<uniform> crop:vec4f;
        @vertex fn vs(@builtin(vertex_index) i:u32)->Vertex{
            let q=vec2f(f32((i<<1u)&2u),f32(i&2u));
            return Vertex(vec4f(q*vec2f(2.,-2.)+vec2f(-1.,1.),0.,1.),crop.xy+q*crop.zw);
        }
        @fragment fn fs(v:Vertex)->@location(0) vec4f{return textureSample(src,samp,v.uv);}
    `});
    const blitters=new Map();
    function submit(){
        endPass();
        vertices.flush();indices.flush();params.flush();
        device.queue.submit([encoder.finish()]);encoder=null;
    }
    function blit(from,to,src,dst){
        if(!from||!to||from.image===to.image)return;
        let pipeline=blitters.get(to.format);
        if(!pipeline){
            pipeline=device.createRenderPipeline({layout:'auto',vertex:{module:copyModule,entryPoint:'vs'},
                fragment:{module:copyModule,entryPoint:'fs',targets:[{format:to.format}]}});
            blitters.set(to.format,pipeline);
        }
        const w=from.image.width/(from.scale||1),h=from.image.height/(from.scale||1);
        const crop=new Float32Array(src?[src[0]/w,src[1]/h,(src[2]-src[0])/w,(src[3]-src[1])/h]:[0,0,1,1]);
        if(!params.fits(256))submit();
        const offset=params.write(crop,256);
        const group=device.createBindGroup({layout:pipeline.getBindGroupLayout(0),entries:[
            {binding:0,resource:from.view},{binding:1,resource:sampler},{binding:2,resource:{buffer:params.buffer,offset,size:16}}]});
        begin(to,null,dst?0:1);
        const rect=dst||[0,0,to.image.width,to.image.height];
        const s=dst&&to.scale||1;
        pass.setViewport(rect[0]*s,rect[1]*s,(rect[2]-rect[0])*s,(rect[3]-rect[1])*s,0,1);
        pass.setScissorRect(0,0,to.image.width,to.image.height);
        pass.setPipeline(pipeline);pass.setBindGroup(0,group);pass.draw(3);stats.blits++;
    }
    function stretch(src,srect,dst,drect){
        const to=surface(dst);
        blit(surface(src),to,srect,drect);
        if(obj(dst)?.kind==='backbuffer')screen=to;
    }
    const factors=['','zero','one','src','one-minus-src','src-alpha','one-minus-src-alpha',
        'dst-alpha','one-minus-dst-alpha','dst','one-minus-dst','src-alpha-saturated'];
    const compare=['always','never','less','equal','less-equal','greater','not-equal','greater-equal','always'];
    const stencilOp=['keep','keep','zero','replace','increment-clamp','decrement-clamp','invert','increment-wrap','decrement-wrap'];
    function pipelineLayout(s){
        const entries=[];
        for(const {slot,binding,dim} of s.samplers){
            const visibility=slot>=257?GPUShaderStage.VERTEX:GPUShaderStage.FRAGMENT;
            const viewDimension=dim===3?'cube':dim===4?'3d':'2d';
            entries.push({binding,visibility,texture:{viewDimension}},
                {binding:binding+1,visibility,sampler:{}});
        }
        for(const [binding,visibility,n] of [[40,GPUShaderStage.VERTEX,s.vcCount],[41,GPUShaderStage.FRAGMENT,s.pcCount]]){
            if(n)entries.push({binding,visibility,buffer:{type:'uniform',hasDynamicOffset:true,minBindingSize:n*16}});
        }
        return device.createPipelineLayout({bindGroupLayouts:[device.createBindGroupLayout({entries})]});
    }
    function program(fx,decl,d,format,hasDepth){
        let cache=programs.get(fx);
        if(!cache)programs.set(fx,cache=new Map());
        const rs=d.rs,strides=d.streams.map(s=>s.stride);
        const mode=[format,hasDepth,rs[7],rs[14],rs[22],rs[23],rs[168],
            ...(rs[15]?[rs[25],rs[24]]:[0,0]),...(rs[27]?[rs[19],rs[20],rs[171]]:[0,0,0]),
            ...(rs[52]?rs.slice(52,60):[])].join(',');
        const key=d.vdecl+'|'+strides.join(',')+'|'+mode;
        if(cache.has(key))return cache.get(key);
        const vs=readShader(fx,'vs'),ps=readShader(fx,'ps');
        const s=translate(vs,ps,decl,strides,{alphaFunc:rs[15]?rs[25]:8,alphaRef:rs[24]});
        const signature=mode+JSON.stringify(s.buffers)+s.code;
        let pipeline=pipelines.get(signature);
        if(!pipeline){
            const module=device.createShaderModule({code:s.code,label:'SM3 '+fx.length});
            const target={format,writeMask:rs[168]&15};
            if(rs[27]){
                const color={srcFactor:factors[rs[19]],dstFactor:factors[rs[20]],
                    operation:['','add','subtract','reverse-subtract','min','max'][rs[171]]};
                if(!color.srcFactor||!color.dstFactor||!color.operation)throw Error('blend '+mode);
                target.blend={color,alpha:{srcFactor:'one',dstFactor:'one-minus-src-alpha'}};
            }
            const descriptor={label:'FX '+fx.length,layout:pipelineLayout(s),
                primitive:{frontFace:'cw',cullMode:rs[22]===2?'front':rs[22]===3?'back':'none'},
                vertex:{module,entryPoint:'vs',buffers:s.buffers},
                fragment:{module,entryPoint:'fs',targets:[target]}};
            if(hasDepth){
                const state=descriptor.depthStencil={format:'depth24plus-stencil8',
                    depthWriteEnabled:!!(rs[7]&&rs[14]),depthCompare:rs[7]?compare[rs[23]]:'always'};
                if(rs[52]){
                    state.stencilFront=state.stencilBack={compare:compare[rs[56]],failOp:stencilOp[rs[53]],
                        depthFailOp:stencilOp[rs[54]],passOp:stencilOp[rs[55]]};
                    state.stencilReadMask=rs[58]&255;state.stencilWriteMask=rs[59]&255;
                }
            }
            pipeline=device.createRenderPipeline(descriptor);
            stats.programs++;pipelines.set(signature,pipeline);
        }
        const bindings=[];
        if(s.vcCount)bindings.push([40,uniforms(vs,fx.byName),s.vcCount*16]);
        if(s.pcCount)bindings.push([41,uniforms(ps,fx.byName),s.pcCount*16]);
        const entry={pipeline,samplers:s.samplers,bindings,streams:s.streams,
            layout:pipeline.getBindGroupLayout(0),groups:new WeakMap(),resources:[],
            offsets:new Uint32Array(bindings.length)};
        cache.set(key,entry);return entry;
    }
    // Upload once per frame per buffer. Offset-aligned slices remain immutable
    // while the guest rewrites dynamic buffers between draws.
    function stream(capacity,usage){
        const buffer=device.createBuffer({size:capacity,usage:usage|GPUBufferUsage.COPY_DST});
        const data=new Uint8Array(capacity);
        let cursor=0;
        function write(view,alignment=4,length=view.byteLength){
            const start=Math.ceil(cursor/alignment)*alignment;
            cursor=start+Math.ceil(length/4)*4;
            if(cursor>capacity)throw Error('Frame upload budget exceeded');
            data.set(new Uint8Array(view.buffer,view.byteOffset,length),start);
            return start;
        }
        function flush(){
            if(cursor)device.queue.writeBuffer(buffer,0,data,0,cursor);
            cursor=0;
        }
        return {buffer,write,flush,fits:bytes=>cursor+bytes<=capacity};
    }
    const vertices=stream(24<<20,GPUBufferUsage.VERTEX),indices=stream(8<<20,GPUBufferUsage.INDEX);
    const params=stream(24<<20,GPUBufferUsage.UNIFORM);
    const buffers=new WeakMap();
    function geometry(t,start,end,upload){
        if(!(t.usage&0x200)&&t.len<=8<<20){
            let record=buffers.get(t);
            if(!record||record.revision!==t.revision){
                const bytes=Math.ceil(t.len/4)*4;
                const buffer=device.createBuffer({size:bytes,usage:GPUBufferUsage.COPY_DST|
                    (t.kind==='ib'?GPUBufferUsage.INDEX:GPUBufferUsage.VERTEX)});
                device.queue.writeBuffer(buffer,0,cpu.byte,t.backing,bytes);
                buffers.set(t,record={buffer,revision:t.revision});
            }
            return [record.buffer,start];
        }
        return [upload.buffer,upload.write(cpu.byte.subarray(t.backing+start,t.backing+end))];
    }
    function indexed(d,type,base,min,nv,first,primitives){
        const fx=obj(d.activeEffect);
        if(type!==4||!fx?.vs||!fx.ps)return skip('state '+type);
        const ib=obj(d.indices),decl=obj(d.vdecl)?.elems;
        if(!decl||!ib?.backing||![101,102].includes(ib.fmt))return skip('buffers');
        const count=primitives*3,size=ib.fmt===102?4:2;
        if(!count||count>1048576||size*(first+count)>ib.len)return skip('index range');
        const color=surface(d.rt[0]||d.backbuffer);
        if(!color)return skip('target '+obj(d.rt[0])?.format);
        const ds=depthFor(d.depth,color);
        let prog;
        try{prog=program(fx,decl,d,color.format,!!ds)}
        catch(e){return skip(e.message)}
        const source=new (size===4?Uint32Array:Uint16Array)(cpu.byte.buffer,ib.backing+size*first,count);
        let low=4294967296,high=0;
        for(let k=0;k<count;k++){
            const i=source[k];
            if(i<low)low=i;if(i>high)high=i;
        }
        if(low<min||high>=min+nv)return skip('index bounds');
        // Flush only between draws, never while a binding references a
        // range in the current batch. More than one batch may make a frame.
        const space=prog.streams.reduce((sum,slot)=>sum+(high-low+1)*d.streams[slot].stride+4,0);
        if(encoder&&(!params.fits(9216)||!vertices.fits(space)||!indices.fits(count*size+4)))submit();
        const vb=[];
        for(const slot of prog.streams){
            const s=d.streams[slot],v=obj(s.vb);
            const start=s.offset+(base+low)*s.stride,end=s.offset+(base+high+1)*s.stride;
            if(!v?.backing||start<0||end>v.len||(start&3))return skip('vertex range');
            vb.push(geometry(v,start,end,vertices));
        }
        const index=geometry(ib,first*size,(first+count)*size,indices);
        // The texture view and sampler identities determine the group.
        // Dynamic uniform offsets are new for each draw. Weak keys let old
        // materials disappear when the guest streams out a district.
        const resources=prog.resources;
        let cache=prog.groups;
        for(const {slot,dim,binding} of prog.samplers){
            const raw=obj(d.textures[slot]),t=texture(raw);
            let view;
            if(t&&t.image!==color.image&&t.dim===dim)view=t.view;
            else{
                const reason=!raw?'empty':!t?`format ${raw.format} ${raw.shape}`:`dim ${t.dim}->${dim}`;
                stats.missingReasons[reason]=(stats.missingReasons[reason]||0)+1;
                view=missing(dim);
            }
            const sampler=getSampler(d,slot,!!t?.unfilterable);
            resources[binding]=view;resources[binding+1]=sampler;
            let next=cache.get(view);
            if(!next)cache.set(view,next=new WeakMap());
            cache=next.get(sampler);
            if(!cache)next.set(sampler,cache=new WeakMap());
        }
        let group=cache.group;
        if(!group){
            const entries=resources.map((resource,binding)=>({binding,resource}));
            for(const [binding,,size] of prog.bindings)
                entries.push({binding,resource:{buffer:params.buffer,offset:0,size}});
            group=cache.group=device.createBindGroup({label:'FX '+fx.length,layout:prog.layout,entries});
            stats.bindCreates++;
        }else stats.bindReuses++;
        for(let i=0;i<prog.bindings.length;i++){
            const [,read,size]=prog.bindings[i];
            prog.offsets[i]=params.write(read(),device.limits.minUniformBufferOffsetAlignment,size);
            stats.uniformBytes+=size;
        }
        begin(color,ds);
        const {width:w,height:h}=color.image,v=d.viewport,scale=color.scale||1;
        if(v&&v.w&&v.h&&(v.x+v.w)*scale<=w&&(v.y+v.h)*scale<=h)
            pass.setViewport(v.x*scale,v.y*scale,v.w*scale,v.h*scale,v.minz,v.maxz);
        else pass.setViewport(0,0,w,h,0,1);
        if(d.rs[174]&&d.scissor){
            const [l,t,r,b]=new Int32Array(d.scissor.buffer,d.scissor.byteOffset,4);
            const x=Math.max(0,Math.min(Math.floor(l*scale),w)),y=Math.max(0,Math.min(Math.floor(t*scale),h));
            pass.setScissorRect(x,y,Math.max(0,Math.min(Math.ceil(r*scale),w)-x),Math.max(0,Math.min(Math.ceil(b*scale),h)-y));
        }else pass.setScissorRect(0,0,w,h);
        if(ds)pass.setStencilReference(d.rs[57]&255);
        pass.setPipeline(prog.pipeline);pass.setBindGroup(0,group,prog.offsets,0,prog.offsets.length);
        for(let k=0;k<vb.length;k++)pass.setVertexBuffer(k,...vb[k]);
        pass.setIndexBuffer(index[0],size===4?'uint32':'uint16',index[1]);
        pass.drawIndexed(count,1,0,-low);draws++;stats.indexed++;
        finalTarget=color;
        if(fx.length===4604)movie=true;
        if(color.format==='rgba16float'&&ds&&color.image.width>=800&&d.rs[14]){
            if(stats.worldSize?.[0]!==w||stats.worldSize?.[1]!==h)stats.worldSize=[w,h];
            stats.worldDraws++;world=true;
        }
    }
    function present(){
        if(!encoder)return;
        const start=performance.now();
        let download;
        if(draws&&(screen||finalTarget)){
            const image=context?context.getCurrentTexture():imageOut;
            blit(screen||finalTarget,{image,format,view:image.createView()});
            endPass();
            if(!context&&free.length&&staging.length){
                download=staging.pop();
                encoder.copyTextureToBuffer({texture:image},{buffer:download,bytesPerRow:stride},[width,height]);
            }else if(!context)stats.dropped++;
        }
        endPass();
        submit();
        if(download){
            const job=display(download,free.pop(),world&&!movie&&cpu.video.stats.opened>=3&&cpu.video.stats.opened===cpu.video.stats.closed);pending.add(job);job.finally(()=>pending.delete(job));
        }
        const scene=world;
        stats.submissions++;stats.moviePresents+=+movie;
        stats.submitMs+=performance.now()-start;
        device.queue.onSubmittedWorkDone().then(()=>{stats.completed++;if(scene)stats.worldPresents++});
        movie=false;world=false;draws=0;screen=finalTarget=null;
    }
    return {indexed,present,clear,fill,stretch,stats,recycle,async done(){
        await device.queue.onSubmittedWorkDone();await Promise.all(pending);
    }};
}
