// Device bindings for commands.cpp. Use the existing translator when creating pipelines.
import create from './commands.mjs';
import {translate} from './sm3.mjs';

const sampleDecl=`
@group(0) @binding(0) var image:texture_2d<f32>;
@group(0) @binding(1) var sm:sampler;
struct Out { @builtin(position) pos:vec4f, @location(0) uv:vec2f, @location(1) tint:vec4f };
`;
const resolve=sampleDecl+`
@vertex fn vs(@builtin(vertex_index) i:u32)->Out {
  let t=vec2f(f32((i<<1u)&2u),f32(i&2u));
  return Out(vec4f(t*vec2f(2,-2)+vec2f(-1,1),0,1),t,vec4f(1));
}
fn luma(c:vec3f)->f32{return dot(c,vec3f(0.2126,0.7152,0.0722));}
fn col(t:vec2f)->vec3f{
  let h=clamp(textureSampleLevel(image,sm,t,0).rgb,vec3f(0),vec3f(1000));
  let base=pow(1.12*h/(h+1.25),vec3f(0.68));
  let v=0.85*h;
  let film=(v*(2.51*v+0.03))/(v*(2.43*v+0.59)+0.14);
  let c=mix(base,film,0.42);
  return saturate(mix(vec3f(luma(c)),c,1.08));
}
@fragment fn fs(o:Out)->@location(0) vec4f{
  let t=o.uv;
  let p=1./vec2f(textureDimensions(image));
  var c=col(t);
  let nw=luma(col(t-p)); let ne=luma(col(t+p*vec2f(1,-1)));
  let sw=luma(col(t+p*vec2f(-1,1))); let se=luma(col(t+p));
  let lo=min(luma(c),min(min(nw,ne),min(sw,se)));
  let hi=max(luma(c),max(max(nw,ne),max(sw,se)));
  if(hi-lo>max(0.045,hi*0.12)){
    let dir=vec2f(sw+se-nw-ne,nw+sw-ne-se);
    let scale=min(abs(dir.x),abs(dir.y))+max(0.008,(nw+ne+sw+se)/32.);
    let d=clamp(dir/scale,vec2f(-6),vec2f(6))*p;
    let inner=0.5*(col(t-d/6.)+col(t+d/6.));
    let wide=0.5*inner+0.25*(col(t-d*0.5)+col(t+d*0.5));
    c=mix(c,select(wide,inner,luma(wide)<lo||luma(wide)>hi),0.8);
  }
  return vec4f(c,1);
}`;
function overlay(kind,stride){
  const mesh=kind===2, tone=kind===1;
  const code=tone?resolve:sampleDecl+`
  struct V { matrix:mat4x4f, colour:vec4f, mode:vec4f };
  @group(0) @binding(40) var<uniform> v:V;
  @vertex fn vs(${mesh?'@location(0) p:vec2f,@location(1) c:vec4f':
    '@location(0) p:vec4f,@location(1) uv:vec2f,@location(2) c:vec4f'})->Out{
    ${mesh?`let t=v.matrix*vec4f(p,0,1);
    let op=v.mode.x;
    var col=c;
    if(op>=0.5){col=c+v.colour;}
    if(op>=1.5){col=c-v.colour;}
    if(op>=2.5){col=c*v.colour;}
    if(op>=3.5){col=(c+v.colour)*0.5;}
    if(op>=4.5){col=v.colour;}
    return Out(vec4f(t.xy*vec2f(2,-2)+vec2f(-1,1),0,t.w),vec2f(0),col);`:
    `let t=v.matrix*(p*vec4f(2,-2,0,1)+vec4f(-1,1,0,0));
    return Out(vec4f(t.xy,0,t.w),uv,c.bgra);`}
  }
  @fragment fn fs(o:Out)->@location(0) vec4f{
    return ${mesh?'o.tint':'textureSample(image,sm,o.uv)*o.tint'};
  }`;
  const formats=mesh?['float32x2','float32x4']:['float32x4','float32x2','unorm8x4'];
  const attributes=formats.map((format,i)=>({format,shaderLocation:i,offset:(mesh?[0,8]:[0,16,24])[i]}));
  return {code,buffers:tone?[]:[{arrayStride:stride,attributes}],streams:tone?[]:[0],
    samplers:mesh?[]:[{slot:0,binding:0,dim:2}],vcCount:tone?0:6,pcCount:0};
}
const factors=['','zero','one','src','one-minus-src','src-alpha','one-minus-src-alpha',
  'dst-alpha','one-minus-dst-alpha','dst','one-minus-dst','src-alpha-saturated'];
const compare=['always','never','less','equal','less-equal','greater','not-equal','greater-equal','always'];
const stencil=['keep','keep','zero','replace','increment-clamp','decrement-clamp','invert','increment-wrap','decrement-wrap'];
const dimension=d=>d===3?'cube':d===4?'3d':'2d';
export async function run({canvas,first,warm,count,get,send,log,dist,ring}){
  const adapter=await navigator.gpu.requestAdapter({powerPreference:'low-power'});
  if(!adapter||adapter.info.isFallbackAdapter)throw Error('No hardware WebGPU');
  const info={device:adapter.info.vendor+' '+adapter.info.architecture,timer:adapter.features.has('timestamp-query')};
  await log(JSON.stringify(info));
  const device=await adapter.requestDevice({requiredFeatures:['texture-compression-bc','timestamp-query']});
  const errors=[],stats={draws:0,skipped:0,pipelines:0,groups:0,uploads:0};
  function error(s){if(errors.length<24){errors.push(s);log(s)}}
  device.onuncapturederror=e=>error(e.error.message);
  device.lost.then(i=>error('lost '+i.message));
  const M=await create();
  const U=GPUBufferUsage,T=GPUTextureUsage;
  const arena=device.createBuffer({size:48<<20,usage:U.COPY_DST|U.UNIFORM|U.INDEX|U.VERTEX});
  const images=new Map(),programs=new Map(),samplers=new Map(),groups=[],pipes=[];
  function image(id,w,h,format,usage,levels=1,layers=1){
    const texture=device.createTexture({size:[w,h,layers],format,usage,mipLevelCount:levels});
    const view=texture.createView({dimension:layers===6?'cube':'2d'});
    images.set(id,{texture,view,format,w,h});return texture;
  }
  const target=T.COPY_SRC|T.COPY_DST|T.TEXTURE_BINDING|T.RENDER_ATTACHMENT;
  const output=image(0,960,540,'rgba8unorm',target);
  const white=image(-1,1,1,'rgba8unorm',T.COPY_DST|T.TEXTURE_BINDING);
  device.queue.writeTexture({texture:white},new Uint8Array(4).fill(255),{},[1,1]);
  function sampler(bits){
    if(!samplers.has(bits)){
      const mode=i=>['repeat','repeat','mirror-repeat','clamp-to-edge','clamp-to-edge','clamp-to-edge'][bits>>>i&7]||'repeat';
      const filter=i=>(bits>>>i&7)===1?'nearest':'linear';
      samplers.set(bits,device.createSampler({addressModeU:mode(0),addressModeV:mode(3),
        addressModeW:mode(6),magFilter:filter(12),minFilter:filter(15),mipmapFilter:filter(18),
        lodMaxClamp:(bits>>>18&7)?32:0}));
    }
    return samplers.get(bits);
  }
  let encoder,pass,format,boot=true,upload;
  const end=()=>{pass?.end();pass=null};
  // Staging copies are encoded between the timestamp markers.
  function stage(data,bytesPerRow,rows){
    const pitch=(bytesPerRow+255)&~255;
    const buffer=device.createBuffer({size:pitch*rows,usage:U.COPY_SRC,mappedAtCreation:true});
    const dst=new Uint8Array(buffer.getMappedRange());
    if(pitch===bytesPerRow)dst.set(data);
    else for(let y=0;y<rows;y++)dst.set(data.subarray(y*bytesPerRow,(y+1)*bytesPerRow),y*pitch);
    buffer.unmap();return {buffer,bytesPerRow:pitch};
  }
  M.api={
    program(id,v,f){programs.set(id,[new Uint32Array(v.buffer),new Uint32Array(f.buffer)])},
    texture(id,w,h,fmt,levels,layers,data){
      stats.uploads++;
      const bc=(fmt&0xffffff)===0x545844,one=fmt>>>24===49;
      const format=bc?(one?'bc1-rgba-unorm':fmt>>>24===51?'bc2-rgba-unorm':'bc3-rgba-unorm'):
        fmt===32?'rgba8unorm':'bgra8unorm';
      const texture=image(id,w,h,format,T.COPY_DST|T.TEXTURE_BINDING,levels,layers);
      let off=0;
      for(let z=0;z<layers;z++)for(let m=0;m<levels;m++){
        const x=Math.max(1,w>>m),y=Math.max(1,h>>m);
        const stride=bc?Math.ceil(x/4)*(one?8:16):x*4,rows=bc?Math.ceil(y/4):y;
        const size=bc?[(x+3)&~3,(y+3)&~3]:[x,y];
        const dest={texture,mipLevel:m,origin:[0,0,z]};
        const src=data.subarray(off,off+stride*rows);
        if(boot)device.queue.writeTexture(dest,src,{bytesPerRow:stride},size);
        else upload.copyBufferToTexture(stage(src,stride,rows),dest,size);
        off+=rows*stride;
      }
    },
    surface(id,w,h,fp,depth){
      if(!images.has(id))image(id,w,h,depth?'depth24plus-stencil8':fp?'rgba16float':'rgba8unorm',depth?T.RENDER_ATTACHMENT:target);
    },
    release(id){images.delete(id);groups.length=0},
    pass(color,depth,flags,rgba,z,ref){
      end();
      const c=images.get(color);
      format=c.format;
      const desc={colorAttachments:[{view:c.view,loadOp:flags&1?'clear':'load',storeOp:'store',
        clearValue:[(rgba>>>16&255)/255,(rgba>>>8&255)/255,(rgba&255)/255,(rgba>>>24)/255]}]};
      if(depth){
        const d=images.get(depth);
        desc.depthStencilAttachment={view:d.view,depthLoadOp:flags&2?'clear':'load',depthStoreOp:'store',
          depthClearValue:z,stencilLoadOp:flags&4?'clear':'load',stencilStoreOp:'store',stencilClearValue:ref};
      }
      pass=encoder.beginRenderPass(desc);
    },
    blit(src,dst,w,h){
      if(boot)return;
      end();
      encoder.copyTextureToTexture({texture:images.get(src).texture},{texture:images.get(dst).texture},[w,h]);
    },
    viewport(x,y,w,h,a,b){pass.setViewport(x,y,w,h,a,b)},
    scissor(x,y,w,h){pass.setScissorRect(x,y,w,h)},
    pipeline(id,shader,kind,strides,decl,depth,mask,cull,ztest,zwrite,zfunc,src,dst,op,alphaFunc,alphaRef,st,slope,bias){
      let s;
      try{
        s=kind?overlay(kind,strides[0]):translate(...programs.get(shader),decl,strides,{alphaFunc,alphaRef});
      }catch(e){error('SM3 '+shader+' '+e);return}
      const module=device.createShaderModule({code:s.code,label:'shader '+shader});
      const target={format,writeMask:mask&15};
      if(src){
        const color={srcFactor:factors[src],dstFactor:factors[dst],operation:['add','add','subtract','reverse-subtract','min','max'][op]};
        target.blend={color,alpha:color};
      }
      const entries=[];
      for(const {slot,binding,dim} of s.samplers){
        const visibility=slot>=257?GPUShaderStage.VERTEX:GPUShaderStage.FRAGMENT;
        entries.push({binding,visibility,texture:{viewDimension:dimension(dim)}},{binding:binding+1,visibility,sampler:{}});
      }
      const bindings=[];
      for(const [binding,visibility,n] of [[40,GPUShaderStage.VERTEX,s.vcCount],[41,GPUShaderStage.FRAGMENT,s.pcCount]]){
        if(n){
          entries.push({binding,visibility,buffer:{hasDynamicOffset:true,minBindingSize:n*16}});
          bindings.push({binding,resource:{buffer:arena,size:n*16}});
        }
      }
      const layout=device.createBindGroupLayout({entries});
      const desc={layout:device.createPipelineLayout({bindGroupLayouts:[layout]}),
        vertex:{module,entryPoint:'vs',buffers:s.buffers},fragment:{module,entryPoint:'fs',targets:[target]},
        primitive:{frontFace:'cw',cullMode:cull===2?'front':cull===3?'back':'none'}};
      if(depth){
        const state=desc.depthStencil={format:'depth24plus-stencil8',depthWriteEnabled:!!(ztest&&zwrite),
          depthCompare:ztest?compare[zfunc]:'always',depthBiasSlopeScale:slope,depthBias:Math.round(bias*16777215)};
        if(st[0]){
          state.stencilFront=state.stencilBack={compare:compare[st[4]],failOp:stencil[st[1]],depthFailOp:stencil[st[2]],passOp:stencil[st[3]]};
          state.stencilReadMask=st[6]&255;state.stencilWriteMask=st[7]&255;
        }
      }
      const pipeline=device.createRenderPipeline(desc);
      pipes[id]={pipeline,layout,bindings,offsets:new Uint32Array(bindings.length),s};
      stats.pipelines++;
    },
    bind(group,id,tex,bits){
      if(!pipes[id])return;
      const {layout,bindings,s}=pipes[id],entries=bindings.slice();
      for(const {slot,binding} of s.samplers){
        const image=images.get(tex[slot]||-1)||images.get(-1);
        entries.push({binding,resource:image.view},{binding:binding+1,resource:sampler(bits[slot])});
      }
      groups[group]=device.createBindGroup({layout,entries});stats.groups++;
    },
    draw(id,group,vc,pc,heap,base,idx,element,n,first,ref){
      const p=pipes[id];
      if(!p){stats.skipped++;return}
      const {pipeline,offsets,s}=p;
      pass.setPipeline(pipeline);
      pass.setStencilReference(ref);
      let j=0;
      if(s.vcCount)offsets[j++]=vc;
      if(s.pcCount)offsets[j]=pc;
      pass.setBindGroup(0,groups[group],offsets,0,offsets.length);
      for(let i=0;i<s.streams.length;i++)pass.setVertexBuffer(i,arena,heap[base+s.streams[i]]);
      if(element){
        pass.setIndexBuffer(arena,element===4?'uint32':'uint16',idx,n*element);
        pass.drawIndexed(n,1,0,-first);
      }else pass.draw(n);
      stats.draws++;
    },
    flush(bytes){
      end();
      if(bytes.length>arena.size)throw Error('upload capacity');
      const src=stage(bytes,bytes.length,1);
      upload.copyBufferToBuffer(src.buffer,0,arena,0,bytes.length);
    },
    unsupported(op){if(boot&&op===9)return;error('unsupported command '+op)}
  };
  let ptr=0,size=0;
  function play(id,bytes){
    if(bytes.length>size){M._free(ptr);ptr=M._malloc(size=bytes.length)}
    M.HEAPU8.set(bytes,ptr);
    const rc=M._replay(ptr,bytes.length,id);
    if(rc)throw Error('decode '+id+' '+rc);
  }
  play(0,await get(0));
  await device.queue.onSubmittedWorkDone();boot=false;
  await log('booted',JSON.stringify(stats));
  const take=ring(first,warm+count);
  const slots=Array.from({length:3},()=>({
    querySet:device.createQuerySet({type:'timestamp',count:2}),
    resolve:device.createBuffer({size:256,usage:U.QUERY_RESOLVE|U.COPY_SRC}),
    read:device.createBuffer({size:16,usage:U.MAP_READ|U.COPY_DST})
  }));
  const rows=[];
  for(let k=0;k<warm+count;k++){
    const id=first+k,slot=slots[k%slots.length],{querySet,resolve,read}=slot;
    await slot.done;
    if(k===warm){await device.queue.onSubmittedWorkDone();stats.draws=stats.skipped=stats.uploads=0}
    const {bytes,release}=await take(id);
    const begin=performance.now();
    upload=device.createCommandEncoder();encoder=device.createCommandEncoder();
    upload.beginComputePass({timestampWrites:{querySet,beginningOfPassWriteIndex:0}}).end();
    play(id,bytes);
    encoder.beginComputePass({timestampWrites:{querySet,endOfPassWriteIndex:1}}).end();
    encoder.resolveQuerySet(querySet,0,2,resolve,0);
    encoder.copyBufferToBuffer(resolve,0,read,0,16);
    device.queue.submit([upload.finish(),encoder.finish()]);
    const row={id,cpu:performance.now()-begin};
    release();
    if(k>=warm)rows.push(row);
    slot.done=read.mapAsync(GPUMapMode.READ).then(()=>{
      const stamps=new BigUint64Array(read.getMappedRange());
      row.gpu=Number(stamps[1]-stamps[0])/1e6;
      read.unmap();
    });
    if(k%50===0)await log('frame',id,row.cpu,JSON.stringify(stats));
  }
  await Promise.all(slots.map(s=>s.done));
  const copy=device.createCommandEncoder();
  const dest=device.createBuffer({size:960*540*4,usage:U.COPY_DST|U.MAP_READ});
  copy.copyTextureToBuffer({texture:output},{buffer:dest,bytesPerRow:960*4},[960,540]);
  device.queue.submit([copy.finish()]);
  await dest.mapAsync(GPUMapMode.READ);
  canvas.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(dest.getMappedRange()),960,540),0,0);
  dest.unmap();
  await send(rows.at(-1).id+'.png',await canvas.convertToBlob());
  const summary={info,stats,cpu:dist(rows.map(r=>r.cpu)),gpu:dist(rows.map(r=>r.gpu))};
  await send('result.json',JSON.stringify({summary,errors,rows}));
}
