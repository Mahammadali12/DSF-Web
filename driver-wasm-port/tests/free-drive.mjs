// Same progression fixture as tools/free-drive.py. The browser test server
// exposes this module only to its disposable benchmark origin.
export async function freeDrive(assets){
    const name='media/ScriptsLuaScripts.fchunk',file=assets.stat(name);
    const data=await assets.read(name,0,file.size);
    const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',data));
    const sha=Array.from(digest,x=>x.toString(16).padStart(2,'0')).join('');
    if(sha!=='17fb9c7208f0b936d3977b04077f7cc49243b14fd3a0112d58f465c7984aa8c0')
        throw Error('Unknown Free Drive fixture version');
    // Select progression 22 using the launcher's constants. Keep cached bytes intact.
    const view=new DataView(data.buffer,data.byteOffset,data.length);
    [14+(0x111<<23)+(0x172<<14),13+(0x12d<<14),13+(0x104<<14)]
        .forEach((value,i)=>view.setUint32(0x13b3d4+4*i,value,true));
    const original=assets.read;
    assets.read=async(path,at,n,...args)=>assets.stat(path)===file?
        data.slice(at,at+n):original(path,at,n,...args);
    postMessage({event:'fixture',mode:'Free Drive',sha});
}

// Use the same initial checkpoint as the native benchmark, in this test profile only.
export async function seedProfile(files){
    const res=await fetch('/tests/seed',{headers:{'X-Test-Seed':'1'}});
    if(!res.ok)throw Error('Missing test save '+res.status);
    const data=new Uint8Array(await res.arrayBuffer());
    if(data.length!==19704)throw Error('Invalid Free Drive save');
    const key=[...files.profileFiles].find(key=>key.endsWith('autosave.dat'));
    files.local.set(key,{data,size:data.length});
    const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',data));
    postMessage({event:'seed',hash:Array.from(digest,x=>x.toString(16).padStart(2,'0')).join('')});
}
