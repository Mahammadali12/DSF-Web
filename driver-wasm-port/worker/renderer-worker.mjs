import create from './host.mjs';

const packet = new ArrayBuffer(568);
const fields = new DataView(packet);
const keys = new Uint8Array(packet);
const mapping = {
  Enter:[13,28], NumpadEnter:[13,156], Escape:[27,1], Tab:[9,15], Space:[32,57],
  ArrowLeft:[37,203], ArrowRight:[39,205], ArrowUp:[38,200], ArrowDown:[40,208],
  ShiftLeft:[16,42], ShiftRight:[16,54], ControlLeft:[17,29], ControlRight:[17,157],
  AltLeft:[18,56], AltRight:[18,184], Backspace:[8,14], Delete:[46,211],
  Home:[36,199], End:[35,207], PageUp:[33,201], PageDown:[34,209], Backquote:[192,41]
};
[30,48,46,32,18,33,34,35,23,36,37,38,50,49,24,25,16,19,31,20,22,47,17,45,21,44]
  .forEach((s,i)=>mapping['Key'+String.fromCharCode(65+i)]=[65+i,s]);
for(let i=0;i<10;i++)mapping['Digit'+i]=[48+i,i?i+1:11];
for(let i=1;i<=12;i++)mapping['F'+i]=[111+i,i<11?58+i:76+i];

function key(code,down){
  if(!mapping[code])return;
  const [vk,scan]=mapping[code];
  keys[4+vk]=down?scan:0;
  keys[260+scan]=down?128:0;
}
function script(test){
  const events=new Map(),tokens=test.trim().split(/\s+/);
  const aliases={Return:'Enter',Left_Shift:'ShiftLeft',Left_Ctrl:'ControlLeft',
    Up:'ArrowUp', Down:'ArrowDown', Left:'ArrowLeft', Right:'ArrowRight'};
  for(let i=0;i+2<tokens.length;i+=3){
    const name=tokens[i+1],code=aliases[name]??(name.length===1?'Key'+name:name);
    if(!mapping[code])throw Error('Unknown test key '+name);
    for(const [frame,down] of [[+tokens[i],true],[+tokens[i]+Number(tokens[i+2]),false]]){
      if(!events.has(frame))events.set(frame,[]);
      events.get(frame).push(()=>key(code,down));
    }
  }
  return events;
}

function database(){
  return new Promise((resolve,reject)=>{
    const open=indexedDB.open('dsf-local',1);
    open.onupgradeneeded=()=>open.result.createObjectStore('profile');
    open.onerror=()=>reject(open.error);
    open.onsuccess=()=>resolve(open.result);
  });
}
function checkpoint(db,data){
  return new Promise((resolve,reject)=>{
    const tx=db.transaction('profile',data?'readwrite':'readonly');
    const store=tx.objectStore('profile');
    const read=store.get('autosave');
    read.onsuccess=()=>{
      if(data){
        if(read.result)store.put(read.result,'previous');
        store.put(data,'autosave');
      }
    };
    tx.onabort=()=>reject(tx.error);
    tx.oncomplete=()=>resolve(read.result);
  });
}
let socket;
function submit(M,ptr,size){
  const frame=M._submit(ptr,size);
  if(frame<0)throw Object.assign(Error('_submit returned '+frame+' for '+size+' bytes'),{code:frame});
  return frame;
}
function failure(err){
  if(socket)socket.onmessage=null;
  postMessage({status:String(err)});
  if(socket?.readyState===1)socket.send('error '+err);
  socket?.close();
}
async function start(canvas,token){
  const db=await database();
  const save=await checkpoint(db);
  const M=await create({printErr:s=>socket?.send('log '+s)});
  self.document={querySelector:s=>s==='#canvas'?canvas:null};
  M._start();
  delete self.document;
  const gl=M.ctx;
  const debug=gl.getExtension('WEBGL_debug_renderer_info');
  const device=gl.getParameter(debug?.UNMASKED_RENDERER_WEBGL??gl.RENDERER);
  if(!gl.getExtension('WEBGL_compressed_texture_s3tc')||!gl.getExtension('EXT_color_buffer_float'))
    throw Error('WebGL2 requires S3TC and float render targets');
  let options,events,capacity=0,ptr=0,last=0,shift=0,driving=false;
  function orange(x,y,w,h){
    const pixels=new Uint8Array(w*h*4);
    gl.readPixels(x,540-y-h,w,h,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
    let count=0;
    for(let i=0;i<pixels.length;i+=4)
      if(pixels[i]>205&&pixels[i+1]>110&&pixels[i+1]<210&&pixels[i+2]<95)count++;
    return count;
  }
  const suffix='?key='+encodeURIComponent(token);
  socket=new WebSocket('ws://'+location.host+'/play'+suffix);
  socket.binaryType='arraybuffer';
  socket.onclose=()=>postMessage({status:'Session closed'});
  socket.onerror=()=>postMessage({status:'Could not connect to the local launcher'});
  socket.onmessage=async ({data})=>{
    try{
      if(data==='stop'){socket.close();return;}
      if(typeof data==='string'){
        const message=JSON.parse(data);
        if(message.keys!==undefined){
          keys.fill(0,0,544);
          events=new Map([...script(message.keys)].map(([i,list])=>[message.frame+i,list]));
          return;
        }
        options=message;
        events=script(options.test);
        if(options.movies){
          const movies=new Worker('./movie-worker.mjs',{type:'module'});
          movies.onmessage=({data})=>postMessage(data,[data.pcm]);
          movies.onerror=e=>failure(e.message);
          movies.postMessage({url:'ws://'+location.host+'/movies'+suffix,mute:options.mute});
        }
        socket.send(save??new ArrayBuffer(0));
        socket.send('log '+device);
        postMessage({mute:options.mute});
        return;
      }
      const type=new DataView(data).getUint32(0,true);
      if(type===0x45564153||type===0x434e5953){
        if(data.byteLength!==19708)throw Error('Invalid autosave');
        const bytes=data.slice(4);
        await checkpoint(db,bytes);
        const stored=new Uint8Array(await checkpoint(db)), expected=new Uint8Array(bytes);
        if(stored.length!==bytes.byteLength||!stored.every((v,i)=>v===expected[i]))
          throw Error('Autosave readback mismatch');
        if(socket.readyState===1)socket.send('log IndexedDB stored '+stored.length);
        if(type===0x434e5953)socket.send('committed');
        return;
      }
      const t=performance.now();
      if(data.byteLength>capacity){
        M._free(ptr);
        capacity=Math.max(data.byteLength,4<<20);
        ptr=M._malloc(capacity);
        if(!ptr)throw Error('Frame allocation failed');
      }
      M.HEAPU8.set(new Uint8Array(data),ptr);
      const frame=submit(M,ptr,data.byteLength);
      if(frame!==last+1)throw Error('Invalid frame '+frame+' after '+last);
      last=frame;
      gl.flush();
      const now=performance.now();
      for(const change of events.get(frame)??[])change();
      if(options.autoShift&&frame>=2960&&!driving){
        if(frame===shift+8)key('ShiftLeft',false);
        if(frame%10===0){
          // Shift selector has three short rating bars. The driving HUD
          // has a single wide bar. Only read pixels before the timed run.
          if(orange(735,473,135,14)>450){
            driving=true;
            key('ShiftLeft',false);
            key('ArrowUp',true);
            socket.send('log driving HUD '+frame);
          }else if(frame>shift+80&&orange(778,310,80,68)>130){
            shift=frame;
            key('ShiftLeft',true);
            socket.send('log Shift selection '+frame);
          }
          if(frame>=options.begin&&!driving)throw Error('No HUD at benchmark start');
        }
      }
      fields.setUint32(544,frame,true);
      fields.setUint32(548,M._draws(),true);
      fields.setFloat64(552,now,true);
      fields.setFloat64(560,now-t,true);
      if(frame===options.stop&&options.every&&frame%options.every===0){
        const blob=await canvas.convertToBlob();
        await fetch('/shot/'+frame+suffix,{method:'POST',body:blob});
      }
      socket.send(packet);
      keys.fill(0,524,536);
      if(frame===1)postMessage({status:''});
      if(frame%120===1){
        if(gl.isContextLost())throw Error('WebGL context lost');
        const error=gl.getError();
        if(error)socket.send('log GL error '+error+' frame '+frame);
      }
      if(frame!==options.stop&&options.every&&frame%options.every===0){
        const blob=await canvas.convertToBlob();
        await fetch('/shot/'+frame+suffix,{method:'POST',body:blob});
      }
    }catch(e){failure(e);}
  };
}
onmessage=({data:d})=>{
  if(d.shared){ready=setupShared(d);ready.catch(sharedError);return}
  if(d.slot!==undefined){
    ready.then(draw=>{
      if(stopped)return;
      try{draw(d.slot)}catch(e){sharedError(e)}
    },sharedError);
    return;
  }
  if(d.audio&&socket?.readyState===1)socket.send('log audio '+d.audio);
  if(d.canvas)start(d.canvas,d.token).catch(failure);
  if(d.code)key(d.code,d.down);
  if(d.blur)keys.fill(0,0,544);
  if(d.mouse){
    fields.setInt32(516,d.x,true);fields.setInt32(520,d.y,true);
    for(const [off,delta] of [[524,d.dx],[528,d.dy],[532,d.wheel]])
      fields.setInt32(off,fields.getInt32(off,true)+delta,true);
    for(let i=0;i<8;i++)keys[536+i]=d.buttons&(1<<i)?128:0;
  }
};

// The translated game publishes one or more ordered chunks per Present.
let ready,queue,stopped=false;
async function setupShared({canvas,shared,audit,benchmark,breakdown}){
  const {frameQueue}=await import('./shared.mjs');
  const q=queue=frameQueue(shared);
  const M=await create({printErr:console.warn});
  canvas.addEventListener("webglcontextcreationerror",e=>postMessage({event:"glError",reason:e.statusMessage}));
  canvas.addEventListener('webglcontextlost',e=>sharedError(Error('WebGL context lost '+e.statusMessage)));
  self.document={querySelector:s=>s==='#canvas'?canvas:null};
  try{M._start()}finally{delete self.document}
  const gl=M.ctx;
  if(!gl.getExtension('WEBGL_compressed_texture_s3tc')||!gl.getExtension('EXT_color_buffer_float'))
    throw Error('WebGL2 requires S3TC and float render targets');
  const debug=gl.getExtension('WEBGL_debug_renderer_info');
  postMessage({event:'renderer',device:gl.getParameter(debug?.UNMASKED_RENDERER_WEBGL??gl.RENDERER),
    width:gl.drawingBufferWidth,height:gl.drawingBufferHeight,shared:shared instanceof SharedArrayBuffer});
  function orange(x,y,w,h){
    const pixels=new Uint8Array(w*h*4);
    gl.readPixels(x,540-y-h,w,h,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
    let count=0;
    for(let i=0;i<pixels.length;i+=4)
      if(pixels[i]>205&&pixels[i+1]>110&&pixels[i+1]<210&&pixels[i+2]<95)count++;
    return count;
  }
  let driving=false;
  const timer=audit&&gl.getExtension('EXT_disjoint_timer_query_webgl2');
  if(breakdown&&!timer)throw Error('Per-frame GPU timer unavailable');
  const queries=[];
  let last=0,ptr=0,capacity=0,cpuMs=0,bytes=0,activeQuery;
  return slot=>{
    const t=performance.now(),n=Atomics.load(q.flags,slot);
    if(!n||n>q.slots[slot].length)throw Error('Bad packet size '+n);
    if(n>capacity){
      M._free(ptr);
      capacity=Math.max(n,4<<20);
      ptr=M._malloc(capacity);
      if(!ptr)throw Error('Draw buffer allocation failed');
    }
    M.HEAPU8.set(q.slots[slot].subarray(0,n),ptr);
    Atomics.store(q.flags,slot,0);
    Atomics.notify(q.flags,slot);
    if(timer){
      while(queries.length&&gl.getQueryParameter(queries[0].q,gl.QUERY_RESULT_AVAILABLE)){
        const {q,frame}=queries.shift();
        if(!gl.getParameter(timer.GPU_DISJOINT_EXT))
          postMessage({event:'gpu',frame,ms:gl.getQueryParameter(q,gl.QUERY_RESULT)*1e-6});
        gl.deleteQuery(q);
      }
    }
    if(!activeQuery&&timer&&(breakdown&&driving||last%30===29)&&queries.length<64){
        activeQuery=gl.createQuery();
        gl.beginQuery(timer.TIME_ELAPSED_EXT,activeQuery);
    }
    const frame=submit(M,ptr,n);
    bytes+=n;
    if(frame===0){cpuMs+=performance.now()-t;return}
    if(activeQuery){
        gl.endQuery(timer.TIME_ELAPSED_EXT);
        queries.push({q:activeQuery,frame});
        activeQuery=null;
    }
    if(frame!==last+1)throw Error('Unexpected frame '+frame+' after '+last);
    last=frame;
    gl.flush();
    const time=performance.now();
    const draws=M._draws();
    let select=false;
    if(benchmark&&!driving&&draws>300&&frame%10===0){
      driving=orange(735,473,135,14)>450;
      select=!driving&&orange(778,310,80,68)>130;
    }
    postMessage({event:'frame',frame,time,cpuMs:cpuMs+time-t,bytes,draws,select,driving});
    bytes=cpuMs=0;
    if(audit&&(frame===1||frame===10||frame%60===0)){
      canvas.convertToBlob().then(body=>fetch('/shot/'+frame,{method:'POST',body}));
      if(gl.isContextLost())throw Error('WebGL context lost');
    }
  };
}
function sharedError(e){
  if(stopped)return;
  stopped=true;
  queue?.stop(e.code<0?e.code:1);
  postMessage({event:'error',message:String(e)+' '+e.stack});
}
