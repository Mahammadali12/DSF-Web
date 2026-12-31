// D: is a case-insensitive, read-only manifest. C: is a private profile.
// All offsets are JS safe integers, including offsets beyond signed 32 bits.
export function installFiles({api,check,byte,err,put,u32,string,sendText,assets,profile,folders,closeExtra,signalEvent}){
    const dirs=new Set(['C:','D:',profile,...folders.values(),'C:\\Temp','C:\\Windows'].map(p=>p.toLowerCase()));
    // SHGetFolderPath returns an absolute path. Its ancestors must also exist.
    for(const dir of dirs){
        const split=dir.lastIndexOf("\\");
        if(split>0)dirs.add(dir.slice(0,split));
    }
    const handles=new Map(),local=new Map();
    const ubi=profile.toLowerCase()+'\\documents\\ubisoft\\driver san francisco';
    for(const d of ['', '\\temp', '\\temp\\dfroot', '\\temp\\dftemp', '\\player', '\\player\\savegames', '\\player\\replays'])
        dirs.add(ubi+d);
    dirs.add(profile.toLowerCase()+'\\documents\\ubisoft');
    const seed=(rel,text)=>{
        const data=new TextEncoder().encode(text);
        local.set(ubi+'\\'+rel,{size:data.length,data});
    };
    seed('offline.ini','OnlineUserName Player');
    seed('graphics.ini','Fullscreen = 0\r\nVSync = 0\r\nPreciseVSync = 0\r\nWidth = 960\r\nHeight = 540\r\nRenderQuality = 0\r\nAntiAliasing = 0\r\nRadialBlur = 0\r\n');
    let next=0x400, cwd='d:';
    function normalize(raw){
        let s=raw.replaceAll('/','\\').toLowerCase();
        if(s.startsWith('\\\\?\\'))s=s.slice(4);
        if(s.startsWith('\\\\'))throw Error('UNC paths unavailable');
        if(!/^[a-z]:/.test(s))s=cwd+(s.startsWith('\\')?'':'\\')+s;
        const [drive,...parts]=s.split('\\'),result=[drive];
        for(const part of parts){
            if(!part||part==='.')continue;
            if(part==='..'){if(result.length>1)result.pop();continue}
            if(part.includes(':'))throw Error('Invalid file stream');
            result.push(part);
        }
        return result.join('\\');
    }
    const parent=s=>s.slice(0,s.lastIndexOf('\\'));
    const game=s=>s.startsWith('d:\\') && assets?.stat(s);
    const directory=s=>dirs.has(s)|| (s.startsWith('d:') && assets?.isDirectory(s));
    const fail=(code,v=0)=>{err(code);return v};
    const writeable=s=>s.startsWith(profile.toLowerCase()+'\\')||s.startsWith('c:\\temp\\');
    const searches=new Map();
    function find(path){
        const root=parent(path)+'\\';
        const pattern=path.slice(root.length);
        // Match exactly one path component. No guest-provided RegExp.
        const match=(name)=>{
            if(pattern==='*.*')return true;
            let i=0,j=0,star=-1,retry=0;
            while(i<name.length){
                if(pattern[j]==='*'){star=j++;retry=i}
                else if(pattern[j]==='?'||pattern[j]===name[i]){i++;j++}
                else if(star>=0){j=star+1;i=++retry}
                else return false;
            }
            while(pattern[j]==='*')j++;
            return j===pattern.length;
        };
        const result=new Map();
        function add(full,size,dir){
            if(!full.toLowerCase().startsWith(root))return;
            const parts=full.slice(root.length).split('\\'),name=parts[0];
            if(!name||!match(name.toLowerCase()))return;
            const folder=dir||parts.length>1;
            result.set(name.toLowerCase(),{name,attr:folder?16:32,size:folder?0:size});
        }
        if(root.startsWith('d:'))for(const f of assets.entries())add('D:\\'+f.name.replaceAll('/','\\'),f.size,false);
        for(const dir of dirs)add(dir,0,true);
        for(const [name,f] of local)add(name,f.size,false);
        return [...result.values()];
    }
    function nextFile(h,out,wide){
        const search=searches.get(h);
        if(!search)return fail(6);
        const f=search.list[search.index++];
        if(!f)return fail(18);
        const n=wide?592:320;
        check(out,n,2);byte.fill(0,out,out+n);put(out,f.attr);
        put(out+28,Math.floor(f.size/4294967296));put(out+32,f.size);
        sendText(out+44,f.name.slice(0,259),wide);return 1;
    }
    api('FindClose',1,h=>searches.delete(h)?1:fail(6));
    for(const suffix of ['A','W']){
        const wide=suffix==='W',nameOf=p=>normalize(string(p,wide));
        api('FindFirstFile'+suffix,2,(p,out)=>{
            const list=find(nameOf(p));
            if(!list.length)return fail(2,-1);
            const h=next;next+=4;
            searches.set(h,{list,index:0});nextFile(h,out,wide);return h;
        });
        api('FindNextFile'+suffix,2,(h,out)=>nextFile(h,out,wide));
        api('GetCurrentDirectory'+suffix,2,(n,p)=>{
            const name=cwd.length===2?cwd+'\\':cwd;
            if(n<=name.length)return name.length+1;
            sendText(p,name,wide);return name.length;
        });
        api('SetCurrentDirectory'+suffix,1,p=>{
            const name=nameOf(p);
            if(!directory(name))return fail(3);
            cwd=name;return 1;
        });
        api('GetFileAttributes'+suffix,1,p=>{
            const name=nameOf(p);
            if(directory(name))return 16;
            if(game(name)||local.has(name))return 32;
            return fail(directory(parent(name))?2:3,-1);
        });
        api('GetFileAttributesEx'+suffix,3,(p,level,out)=>{
            if(level!==0||!out)return fail(87);
            const name=nameOf(p),dir=directory(name),file=game(name)||local.get(name);
            if(!dir&&!file)return fail(directory(parent(name))?2:3);
            const size=dir?0:file.size;
            check(out,36,2);
            byte.fill(0,out+4,out+28); // The manifest does not expose timestamps.
            put(out,dir?16:32);
            put(out+28,Math.floor(size/4294967296));put(out+32,size);
            return 1;
        });
        api('CreateDirectory'+suffix,2,p=>{
            const name=nameOf(p);
            if(directory(name))return fail(183);
            if(!writeable(name))return fail(5);
            if(!directory(parent(name)))return fail(3);
            dirs.add(name);return 1;
        });
        api('CreateFile'+suffix,7,(p,access,share,sec,creation,flags,template)=>{
            const name=nameOf(p),asset=game(name),old=local.get(name);
            const write=(access&0x40000000)!==0;
            if(creation<1||creation>5)return fail(87,-1);
            if(!directory(parent(name)))return fail(3,-1);
            if((asset||old)&&creation===1)return fail(80,-1);
            if(!asset&&!old&&(creation===3||creation===5))return fail(2,-1);
            if(directory(name)||(!writeable(name)&&(write||!asset||creation===2||creation===5)))return fail(5,-1);
            if(creation===2||creation===4)err(old||asset?183:0);
            if(!asset&&(!old||creation===2||creation===5))local.set(name,{size:0,data:new Uint8Array()});
            const h=next;next+=4;
            handles.set(h,{name,pos:0,file:asset||local.get(name),write,read:!!(access&0x80000000)});
            return h;
        });
    }
    api('GetOverlappedResult',4,(h,over,bytes,wait)=>{
        const f=handles.get(h);if(!f)return fail(6,0);
        check(over,20);if(bytes)put(check(bytes,4,2),u32(over+4));
        err(0);return 1;
    });
    api('GetFileType',1,h=>handles.has(h)?1:fail(6));
    const profileFiles=new Set(['offline.ini','graphics.ini','player\\savegames\\autosave.dat'].map(f=>ubi+'\\'+f));
    let commit;
    api('CloseHandle',1,h=>{
        const f=handles.get(h);
        if(!f)return closeExtra?.(h)?1:fail(6);
        handles.delete(h);
        if(commit&&f.write&&profileFiles.has(f.name)){
            return commit(f.name,f.file.data).then(()=>1,()=>fail(112));
        }
        return 1;
    });
    api('GetFileSize',2,(h,hi)=>{
        const f=handles.get(h);if(!f)return fail(6,-1);
        if(hi)put(check(hi,4,2),Math.floor(f.file.size/4294967296));
        return f.file.size>>>0;
    });
    api('GetFileSizeEx',2,(h,p)=>{
        const f=handles.get(h);if(!f)return fail(6,0);
        check(p,8,2);put(p,f.file.size>>>0);put(p+4,Math.floor(f.file.size/4294967296));return 1;
    });
    api('SetFilePointerEx',5,(h,lo,hi,out,origin)=>{
        const f=handles.get(h);if(!f)return fail(6,0);
        const delta=(hi|0)*4294967296+lo;
        const end=[0,f.pos,f.file.size][origin]+delta;
        if(!Number.isSafeInteger(end))return fail(87,0);
        if(end<0)return fail(131,0);
        f.pos=end;if(out){check(out,8,2);put(out,end>>>0);put(out+4,Math.floor(end/4294967296))}return 1;
    });
    api('SetFilePointer',4,(h,lo,hi,origin)=>{
        const f=handles.get(h);if(!f)return fail(6,-1);
        const delta=hi?(u32(check(hi,4))|0)*4294967296+lo:lo|0;
        const end=[0,f.pos,f.file.size][origin]+delta;
        if(!Number.isSafeInteger(end))return fail(87,-1);
        if(end<0)return fail(131,-1);
        f.pos=end;
        if(hi)put(check(hi,4,2),Math.floor(end/4294967296));
        return end>>>0;
    });
    api('ReadFile',5,async(h,p,n,count,over)=>{
        const f=handles.get(h);
        if(count)put(check(count,4,2),0);
        if(!f||!f.read)return fail(f?5:6);
        let at=f.pos;
        if(over){
            check(over,20,2);
            at=(u32(over+8)>>>0)+(u32(over+12)>>>0)*4294967296;
            n=Math.min(n,Math.max(0,f.file.size-at));
            if(n){check(p,n,2);const b=f.file.data?.subarray(at,at+n)??await assets.read(f.name,at,n);
                byte.set(b,p);put(over+4,b.length);if(count)put(count,b.length);put(over,0)}
            else {put(over+4,0);put(over,0)}
            const ev=u32(over+16);if(ev)signalEvent?.(ev);
            err(0);
            return 1;
        }
        n=Math.min(n,Math.max(0,f.file.size-f.pos));
        if(!n){err(0);return 1}
        check(p,n,2);
        const b=f.file.data?.subarray(f.pos,f.pos+n)??await assets.read(f.name,f.pos,n);
        byte.set(b,p);f.pos+=b.length;
        if(count)put(count,b.length);
        err(0);return 1;
    });
    // The temporary driving replay grows throughout play. Store it in pages
    // so every append neither copies the entire recording nor runs into the
    // profile-file ceiling. Holes from a seek read as zeroes.
    function replayData(){
        const pages=new Map(),size=65536;
        function transfer(bytes,at,write){
            for(let i=0;i<bytes.length;){
                const page=Math.floor((at+i)/size),off=(at+i)%size;
                const n=Math.min(size-off,bytes.length-i);
                if(write&&!pages.has(page))pages.set(page,new Uint8Array(size));
                const block=pages.get(page);
                if(write)block.set(bytes.subarray(i,i+n),off);
                else if(block)bytes.set(block.subarray(off,off+n),i);
                i+=n;
            }
        }
        return {set(bytes,at){transfer(bytes,at,true)},subarray(at,end){
            const bytes=new Uint8Array(end-at);transfer(bytes,at,false);return bytes;
        }};
    }
    function extend(f,end){
        if(!Number.isSafeInteger(end))return false;
        if(end<=f.file.size)return true;
        if(f.name.endsWith('\\dng.replay')&&!profileFiles.has(f.name)){
            if(!f.file.size)f.file.data=replayData();
        }else{
            if(end>16*1024*1024)return false;
            const data=new Uint8Array(end);data.set(f.file.data);f.file.data=data;
        }
        f.file.size=end;
        return true;
    }
    api('WriteFile',5,(h,p,n,count,over)=>{
        if(count)put(check(count,4,2),0);
        if(over){
            check(over,20,2);const f=handles.get(h);
            if(!f||!f.write||!f.file.data)return fail(f?5:6);
            const at=(u32(over+8)>>>0)+(u32(over+12)>>>0)*4294967296,end=at+n;
            check(p,n);
            if(!extend(f,end))return fail(112);
            f.file.data.set(byte.subarray(p,p+n),at);put(over,0);put(over+4,n);if(count)put(count,n);
            const ev=u32(over+16);if(ev)signalEvent?.(ev);return 1;
        }
        const f=handles.get(h);
        if(!f||!f.write||!f.file.data)return fail(f?5:6);
        if(!n)return 1;
        check(p,n);
        const end=f.pos+n;
        if(!extend(f,end))return fail(112);
        f.file.data.set(byte.subarray(p,p+n),f.pos);f.pos=end;if(count)put(count,n);return 1;
    });
    return {handles,local,dirs,profileFiles,onCommit(fn){commit=fn}};
}
