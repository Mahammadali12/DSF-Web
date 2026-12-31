// Only completed profile writes survive tab closure. All game assets stay read-only.
export async function mountProfile(files,notify){
    const db=await new Promise((resolve,reject)=>{
        const req=indexedDB.open('dsf-translated',1);
        req.onupgradeneeded=()=>req.result.createObjectStore('files');
        req.onsuccess=()=>resolve(req.result);
        req.onerror=()=>reject(req.error);
    });
    const valid=(key,bytes)=>bytes instanceof Uint8Array&&
        (key.endsWith('autosave.dat')?bytes.length===19704:bytes.length>0&&bytes.length<=65536);
    function transaction(key,data){
        return new Promise((resolve,reject)=>{
            const tx=db.transaction('files',data?'readwrite':'readonly');
            const store=tx.objectStore('files');
            const read=store.get(key);
            if(data)read.onsuccess=()=>{
                if(valid(key,read.result))store.put(read.result,'previous/'+key);
                store.put(data,key);
            };
            tx.oncomplete=()=>resolve(read.result);
            tx.onabort=()=>reject(tx.error);
        });
    }
    async function report(event,key,bytes){
        const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
        const hash=Array.from(digest,x=>x.toString(16).padStart(2,'0')).join('');
        notify({event,key,size:bytes.length,hash});
    }
    for(const key of files.profileFiles){
        const bytes=await transaction(key);
        if(bytes===undefined)continue;
        if(!valid(key,bytes))throw Error('Invalid saved profile '+key);
        files.local.set(key,{data:bytes,size:bytes.length});
        await report('restored',key,bytes);
    }
    files.onCommit(async(key,bytes)=>{
        try{
            if(!valid(key,bytes))throw Error('Incomplete profile write');
            await transaction(key,bytes);
            const saved=await transaction(key);
            if(!valid(key,saved)||saved.length!==bytes.length||!saved.every((b,i)=>b===bytes[i]))
                throw Error('Save verification failed');
            await report('saved',key,saved);
        }catch(e){
            notify({event:'saveError',message:String(e),key});
            throw e;
        }
    });
    return db;
}
