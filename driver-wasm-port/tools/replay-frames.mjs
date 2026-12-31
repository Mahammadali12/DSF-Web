// Use the same loader, timer queries, and warmup as the reference worker.
import {run} from './reference.mjs';

async function probe(M, gl, log) {
  const packet = new Uint32Array([4,0xff123456,12,1,0,0]);
  const ptr = M._malloc(packet.byteLength);
  M.HEAPU8.set(new Uint8Array(packet.buffer),ptr);
  const rc = M._submit(ptr,packet.byteLength);
  M._free(ptr);
  if(rc<0)throw Error('_submit returned '+rc+' for clear probe');
  const pixel = new Uint8Array(4);
  gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
  if(rc || pixel.join()!=='18,52,86,255')throw Error('clear failed '+pixel);
  await log('WebGL2 clear',pixel);
}

onmessage=({data})=>run(data,probe).catch(e=>
  fetch('error',{method:'POST',body:e+'\n'+e.stack}));
