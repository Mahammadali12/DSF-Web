// The origin exposes only manifest IDs. No path supplied by the guest is a URL.
export const CHUNK=256*1024;
export async function download(url,kind='arrayBuffer'){
    const res=await fetch(url);
    if(!res.ok)throw Error(url+' returned '+res.status);
    return res[kind]();
}
const key=name=>name.replaceAll('\\','/').replace(/^d:\//i,'').toLowerCase();
export async function openAssets(){
    const {files}=await download('/build/files.json','json');
    const names=Object.keys(files).sort();
    const index=new Map(names.map((name,id)=>[key(name),{name,id,size:files[name][0],hash:files[name][1]}]));
    if(index.size!==names.length)throw Error('Ambiguous file names');
    let dir;
    try{
        const root=await navigator.storage.getDirectory();
        dir=await root.getDirectoryHandle('dsf-blocks-v1',{create:true});
    }catch{} // Persistent storage may be disabled.
    const stats={networkBytes:0,memory:0,opfs:0,merged:0,ioMs:0,writes:0,failures:0};
    const cache=new Map(),pending=new Map(),queue=[];
    let active=0;
    async function load(file,j,id){
        const a=j*CHUNK,n=Math.min(CHUNK,file.size-a);
        if(dir)try{
            const handle=await dir.getFileHandle(id);
            const cached=await handle.getFile();
            if(cached.size===n){stats.opfs++;return new Uint8Array(await cached.arrayBuffer())}
        }catch(e){if(e.name!=='NotFoundError')stats.failures++}
        const b=a+n-1;
        const res=await fetch('/asset/'+file.id,{headers:{Range:'bytes='+a+'-'+b}});
        if(res.status!==206 || res.headers.get('Content-Range')!=='bytes '+a+'-'+b+'/'+file.size)
            throw Error('Invalid asset range for '+file.name);
        const data=new Uint8Array(await res.arrayBuffer());
        if(data.length!==n)throw Error('Short read');
        stats.networkBytes+=n;
        if(dir)try{
            const handle=await dir.getFileHandle(id,{create:true});
            const stream=await handle.createWritable();
            await stream.write(data);
            await stream.close();
            stats.writes++;
        }catch{stats.failures++}
        return data;
    }
    function pump(){
        while(active<6 && queue.length){
            queue.sort((a,b)=>b.priority-a.priority);
            const {file,j,id,resolve,reject}=queue.shift();
            active++;
            load(file,j,id).then(data=>{
                cache.set(id,data);
                if(cache.size>128)cache.delete(cache.keys().next().value);
                resolve(data);
            },reject).finally(()=>{pending.delete(id);active--;pump()});
        }
    }
    function get(file,j,priority){
        const id=file.hash+'-'+j;
        if(cache.has(id)){
            const data=cache.get(id);cache.delete(id);cache.set(id,data);stats.memory++;return data;
        }
        if(pending.has(id)){
            const job=pending.get(id);
            job.priority=Math.max(priority,job.priority);
            stats.merged++;return job.promise;
        }
        const job={file,j,id,priority};
        job.promise=new Promise((resolve,reject)=>Object.assign(job,{resolve,reject}));
        pending.set(id,job);queue.push(job);pump();return job.promise;
    }
    const stat=name=>index.get(key(name));
    async function read(name,offset,length,priority=1){
        const f=stat(name);
        if(!f)throw Error('Missing asset '+name);
        if(!Number.isSafeInteger(offset)||offset<0||!Number.isSafeInteger(length)||length<0||length>32*1024*1024)
            throw RangeError('Invalid file span');
        const data=new Uint8Array(Math.max(0,Math.min(length,f.size-offset)));
        const tasks=[],start=performance.now(),end=offset+data.length;
        for(let pos=offset;pos<end;){
            const j=Math.floor(pos/CHUNK),first=pos-j*CHUNK,dest=pos-offset;
            const count=Math.min(end-pos,CHUNK-first);
            tasks.push(Promise.resolve(get(f,j,priority)).then(b=>data.set(b.subarray(first,first+count),dest)));
            pos+=count;
        }
        await Promise.all(tasks);
        stats.ioMs+=performance.now()-start;
        return data;
    }
    return {stat,read,stats,entries:()=>index.values(),isDirectory:p=>Array.from(index.keys()).some(k=>k.startsWith(key(p)+'/'))};
}
