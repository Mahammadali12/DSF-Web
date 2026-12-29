import create from './host.mjs';
import {dist} from './stats.mjs';
const send=(path,body)=>fetch(path,{method:'POST',body});
const log=(...a)=>send('log',a.join(' ')+'\n');
const delay=()=>new Promise(resolve=>setTimeout(resolve,1));
async function get(id){
  const response=await fetch(id+'.bin');
  if(!response.ok)throw Error('frame '+id);
  return new Uint8Array(await response.arrayBuffer());
}
function ring(first,total){
  const producer=new Worker('feed.mjs',{type:'module'});
  const slots=Array.from({length:6},()=>new SharedArrayBuffer(16<<20));
  const ready=new Map();
  let wake,error;
  producer.onmessage=({data})=>{
    if(data.error)error=data.error;
    else ready.set(data.id,data);
    wake?.();
  };
  producer.onerror=e=>{error=e.message;wake?.()};
  producer.postMessage({first,total,slots});
  return async id=>{
    while(!ready.has(id)){
      if(error)throw Error(error);
      await new Promise(resolve=>wake=resolve);
    }
    const {slot,length}=ready.get(id);
    ready.delete(id);
    return {bytes:new Uint8Array(slots[slot],0,length),release:()=>producer.postMessage({slot})};
  }
}
export async function run({first,warm,count,backend},probe){
  const canvas=new OffscreenCanvas(960,540);
  if(backend==='gpu')return (await import('./gpu.mjs')).run({canvas,first,warm,count,get,send,log,dist,ring});
  const errors=[];
  const M=await create({printErr:s=>{if(errors.length<40){errors.push(s);log(s)}}});
  // Emscripten resolves #canvas through querySelector in its standalone worker runtime.
  self.document={querySelector:s=>s==='#canvas'?canvas:null};
  M._start();
  delete self.document;
  const gl=M.ctx, timer=gl.getExtension('EXT_disjoint_timer_query_webgl2');
  const debug=gl.getExtension('WEBGL_debug_renderer_info');
  const info={device:gl.getParameter(debug?.UNMASKED_RENDERER_WEBGL??gl.RENDERER),
    timer:!!timer,bc:!!gl.getExtension('WEBGL_compressed_texture_s3tc'),float:!!gl.getExtension('EXT_color_buffer_float'),isolated:crossOriginIsolated};
  await log(JSON.stringify(info));
  if(/software|swiftshader|llvmpipe/i.test(info.device))throw Error('Software renderer');
  if(probe)await probe(M,gl,log);
  let size=0,ptr=0;
  function play(id,bytes){
    if(bytes.length>size){M._free(ptr);ptr=M._malloc(size=bytes.length);if(!ptr)throw Error('allocation');}
    M.HEAPU8.set(bytes,ptr);
    const rc=M._replay(ptr,bytes.length,id);
    if(rc)throw Error('replay '+id+' error '+rc);
  }
  function check(id){
    const err=gl.getError();
    if(err)log('gl error',id,err);
    if(gl.isContextLost())throw Error('context lost');
  }
  play(0,await get(0));check(0);await log('booted');
  const rows=[],pending=[],take=ring(first,warm+count);
  let disjoint=false;
  for(let k=0;k<warm+count;k++){
    const id=first+k,{bytes,release}=await take(id);
    const q=timer&&gl.createQuery();
    if(q)gl.beginQuery(timer.TIME_ELAPSED_EXT,q);
    const start=performance.now();
    play(id,bytes);
    if(q)gl.endQuery(timer.TIME_ELAPSED_EXT);
    gl.flush();
    const row={id,cpu:performance.now()-start};
    release();
    if(k>=warm)rows.push(row);
    if(q)pending.push({q,row});
    if(k<warm||k===warm+count-1||count<10)check(id);
    if(k%50===0)log('frame',id,row.cpu);
    if(k===warm+count-1||count===0&&k===warm-1)
      await send(id+'.png',await canvas.convertToBlob());
    while(pending.length&&(pending.length>=4||k===warm+count-1)){
      const {q,row}=pending.shift();
      while(!gl.getQueryParameter(q,gl.QUERY_RESULT_AVAILABLE))await delay();
      disjoint ||= gl.getParameter(timer.GPU_DISJOINT_EXT);
      row.gpu=gl.getQueryParameter(q,gl.QUERY_RESULT)/1e6;
      gl.deleteQuery(q);
    }
  }
  const summary={info,disjoint,cpu:dist(rows.map(r=>r.cpu)),gpu:timer&&!disjoint?dist(rows.map(r=>r.gpu)):null};
  await send('result.json',JSON.stringify({summary,errors,rows}));
}
onmessage=e=>run(e.data).catch(e=>send('error',e+'\n'+e.stack));
