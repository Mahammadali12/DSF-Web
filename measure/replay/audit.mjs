// Parse record.cpp packets independently and compare to commands.wasm at
// the exact byte range passed to stage() in WebGPU flush().
import create from '../../.bench/web/commands.mjs';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const read=path=>fs.readFileSync('.bench/'+path);
const l=JSON.parse(read('layout.json'));
globalThis.self=globalThis;
globalThis.fetch=async()=>new Response(read('web/commands.wasm'),{headers:{'Content-Type':'application/wasm'}});
const M=await create();
const dict=new Map(), rows=[];
let spans, tex, draws, bytesSent;
M.api=new Proxy({
  draw(pipe,group,vc,pc,heap,base,idx){
    draws.push([...heap.subarray(base,base+16),idx]);
  },
  texture(){tex++},
  flush(data){
    const bytes=Buffer.from(data.buffer,data.byteOffset,data.length);
    assert.equal(draws.length,spans.length);
    bytesSent=bytes.length;
    let end=0;
    for(const [i,list] of spans.entries()){
      for(const [stream,src] of list){
        const begin=draws[i][stream];
        assert(begin>=end);
        end=begin+src.length;
        assert(bytes.subarray(begin,end).equals(src),'geometry mismatch');
      }
    }
  }
},{get:(obj,k)=>obj[k]??(()=>{})});
for(let f=0;f<=5400;f=f?f+1:5050){
  const buf=read('capture/trace/'+f+'.bin'),u=i=>buf.readUInt32LE(i);
  let v=0,i=0,indexed=0,reused=0;
  spans=[];draws=[];tex=0;bytesSent=0;
  for(let p=0;p<buf.length;){
    const op=u(p),n=u(p+8),key=u(p+12),sent=u(p+16),s=p+20;
    p=s+sent;
    if(op!==l.draw)continue;
    const b=s+l.pipeline+16*(u(s+l.vc)+u(s+l.pc)),cut=b+l.batch;
    if(key&&sent===n)dict.set(key,Buffer.from(buf.subarray(cut,p)));
    if(sent<n){assert.equal(cut,p);reused++}
    const g=sent===n?buf.subarray(cut,p):dict.get(key);
    assert.equal(g.length,n-(cut-s));
    let off=0;
    const list=[];
    for(let j=0;j<16;j++){
      const size=u(b+l.verts)*(j?buf.readUInt16LE(s+l.extra+2*(j-1)):u(b+l.stride));
      if(size)list.push([j,g.subarray(off,off+size)]);
      v+=size;off+=size;
    }
    off+=4; // base vertex
    const size=u(b+l.indices)*u(b+l.element);
    assert.equal(off+size,g.length);
    if(size){list.push([16,g.subarray(off)]);i+=size;indexed++}
    spans.push(list);
  }
  const ptr=M._malloc(buf.length);
  M.HEAPU8.set(buf,ptr);
  assert.equal(M._replay(ptr,buf.length,f),0);
  M._free(ptr);
  if(f>=5101){
    assert(bytesSent>=v+i&&v&&i);
    rows.push({frame:f,draws:draws.length,indexed,reused,vertices:v,indices:i,arena:bytesSent,textures:tex});
  }
}
const keys=Object.keys(rows[0]);
fs.writeFileSync('.bench/uploads.tsv',[keys,...rows.map(Object.values)].map(r=>r.join('\t')).join('\n')+'\n');
console.log('matched frames',rows.length,rows[0].frame,rows.at(-1).frame);
for(const k of keys.slice(1)){
  const a=rows.map(r=>r[k]),sum=a.reduce((x,y)=>x+y,0);
  console.log(k,'total',sum,'mean',sum/a.length,'min',Math.min(...a),'max',Math.max(...a));
}
