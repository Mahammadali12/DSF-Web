import {createProcess} from '../runtime/process.mjs';
import {readFileSync as read,openSync,readSync,closeSync} from 'node:fs';
const files=JSON.parse(read('build/files.json')).files;
const names=new Map(Object.keys(files).map(name=>[name.toLowerCase(),{name,size:files[name][0]}]));
const key=p=>p.toLowerCase().replaceAll('\\','/').replace(/^d:\//,'');
const assets={
    entries:()=>names.values(),
    stat:p=>names.get(key(p)),
    isDirectory:p=>Array.from(names.keys()).some(k=>k.startsWith(key(p)+'/')),
    read(p,offset,size){
        const file=this.stat(p);
        const buf=Buffer.alloc(Math.min(size,Math.max(0,file.size-offset)));
        const fd=openSync('../'+file.name,'r');
        try{if(readSync(fd,buf,0,buf.length,offset)!==buf.length)throw Error('Short read')}
        finally{closeSync(fd)}
        return buf;
    }
};
export function boot({cold=false,onRead,fixed=false}={}){
    const source=onRead?{...assets,read(path,offset,size){
        const data=assets.read(path,offset,size);
        onRead(path,offset,data.length);
        return data;
    }}:assets;
    const download=path=>Uint8Array.from(read(path.slice(1))).buffer;
    return createProcess(new WebAssembly.Module(read('build/driver.wasm')),JSON.parse(read('build/layout.json')),
        new Uint32Array(Uint8Array.from(read('build/dispatch.bin')).buffer),read('../Driver.exe'),source,
        ()=>read('build/video-decoder.wasm'),cold?download:undefined,true,fixed);
}
