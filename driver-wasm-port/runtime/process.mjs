import {movies} from './movies.mjs';
import {directSound} from './sound.mjs';
import {scheduler} from './threads.mjs';
import {virtualMemory} from './virtual.mjs';
import {installInput} from './input.mjs';
import {installFiles} from './files.mjs';
import {installD3D9} from './d3d9.mjs';
import {bind,coldLoader} from './core.mjs';
// Fixed addresses for this PE. Kernel entry tokens lie outside the PE and
// have no bytecode. Unimplemented services always stop the guest.
const TEB=0x300000, PEB=0x310000, TLS=0x320000, KERNEL=0x48000000;
const HEAP=0x2000000, STACK=0x200000;
const align=(n,a)=>Math.ceil(n/a)*a;
// Benchmark time uses integer microseconds. The scheduler advances to a
// finite wakeup only when it cannot run any thread. Measurements always
// use performance.now() even when the guest time source is deterministic.
export function guestClock(fixed=false){
    let ticks=0,idle=0,frames=0;
    const epoch=Date.now();
    return {
        fixed,
        now:fixed?()=>ticks/1000:()=>performance.now(),
        micros:fixed?()=>ticks:()=>Math.trunc(performance.now()*1000),
        date:fixed?()=>epoch+Math.floor(ticks/1000):()=>Date.now(),
        present(){if(fixed){ticks+=33300;frames++}},
        wake(deadline){
            if(!fixed||!Number.isFinite(deadline))throw RangeError('Invalid guest wakeup');
            const next=Math.max(ticks+1,Math.round(deadline*1000));
            idle+=next-ticks;ticks=next;
        },
        stats:()=>({fixed,frames,ticks,idle})
    };
}
export async function createProcess(module,layout,targets,file,assets,codec,download,measure=true,fixed=false) {
    const LIMIT=layout.limit;
    const hash=await crypto.subtle.digest('SHA-256',file);
    if(Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,'0')).join('')!==layout.hash)
        throw Error('Unsupported Driver.exe');
    const cpu=bind(module,layout,targets);
    cpu.mapPE(file);
    const extra=download&&layout.cold?coldLoader(cpu,download):null;
    const {e,byte,word,protect,pages}=cpu;
    const u32=a=>word[a>>>2], put=(a,v)=>word[a>>>2]=v;
    const clock=guestClock(fixed),now=clock.now,ns=now();
    protect(STACK-layout.stackReserve,layout.stackReserve,3);
    protect(TEB,0x40000,3);
    const tls=layout.tls;
    put(TEB,0xffffffff);put(TEB+4,STACK);put(TEB+8,STACK-layout.stackReserve);
    put(TEB+0x18,TEB);put(TEB+0x20,1);put(TEB+0x24,1);
    put(TEB+0x2c,TLS);put(TEB+0x30,PEB);put(PEB+8,layout.base);
    put(tls.index,0);put(TLS,TLS+4096);
    byte.copyWithin(TLS+4096,tls.start,tls.end);
    e.fs.value=TEB;e.esp.value=STACK-0x100;
    const imports=[], names=new Map(), services=new Map();
    const traceName=new Array(128),traceRet=new Array(128);let traceCount=0;
    function register(dll,name) {
        const key=dll.toLowerCase()+'!'+name;
        if(names.has(key))return names.get(key);
        const pc=KERNEL+0x1000+imports.length*16;
        names.set(key,pc);imports.push({dll,name,key,impl:null});return pc;
    }
    for(const {dll,slot,name} of layout.imports)put(slot,register(dll,name));
    function api(name,n,fn) {services.set('kernel32.dll!'+name,{n,fn});}
    function check(p,n,mode=1){
        if(!p || n<0 || p+n>LIMIT)throw RangeError('API span '+p.toString(16));
        for(let a=p>>>12;a<=((p+n-1)>>>12);a++)if(!(pages[a]&mode))throw RangeError('API page '+a.toString(16));
        return p;
    }
    const err=x=>put(e.fs.value+0x34,x);
    const string=(p,wide=false)=>{
        let s='';
        for(let i=0;i<32768;i++,p+=wide?2:1){
            check(p,wide?2:1);
            const c=byte[p]+(wide?byte[p+1]<<8:0);
            if(!c)return s;
            s+=String.fromCharCode(c);
        }
        throw RangeError('Unterminated string');
    };
    const sendText=(p,str,wide=false)=>{
        check(p,(str.length+1)*(wide?2:1),2);
        for(const c of str+'\0'){
            const v=c.charCodeAt(0);byte[p++]=v;if(wide)byte[p++]=v>>8;
        }
        return p;
    };
    const command='"D:\\Driver.exe" -offline';
    sendText(0x330000,command);sendText(0x331000,command,true);
    api('GetCommandLineA',0,()=>0x330000);api('GetCommandLineW',0,()=>0x331000);
    api('GetCurrentProcessId',0,()=>u32(e.fs.value+32));
    api('GetCurrentThreadId',0,()=>u32(e.fs.value+36));
    api('GetCurrentThread',0,()=>-2);api('GetCurrentProcess',0,()=>-1);
    api('GetLastError',0,()=>u32(e.fs.value+0x34));api('SetLastError',1,err);
    api('GetTickCount',0,()=>Math.floor(now()-ns));
  services.set('winmm.dll!timeGetTime',{n:0,fn:()=>Math.floor(now()-ns)});
    function counter(p,value){
        check(p,8,2);put(p,Number(value&0xffffffffn));put(p+4,Number(value>>32n));return 1;
    }
    api('QueryPerformanceCounter',1,p=>counter(p,BigInt(clock.micros())));
    api('QueryPerformanceFrequency',1,p=>counter(p,1000000n));
    const fileTime=ms=>BigInt(Math.trunc(ms))*10000n+116444736000000000n;
    const readFileTime=p=>{check(p,8);return BigInt(u32(p))|(BigInt(u32(p+4))<<32n)};
    function systemTime(p,utc){
        check(p,16,2);
        const d=new Date(clock.date()),g=k=>d[(utc?'getUTC':'get')+k]();
        const v=[g('FullYear'),g('Month')+1,g('Day'),g('Date'),g('Hours'),g('Minutes'),g('Seconds'),g('Milliseconds')];
        for(let i=0;i<8;i++){const x=v[i];byte[p+2*i]=x;byte[p+2*i+1]=x>>>8}
    }
    api('GetSystemTime',1,p=>systemTime(p,true));
    api('GetLocalTime',1,p=>systemTime(p,false));
    api('GetSystemTimeAsFileTime',1,p=>{counter(p,fileTime(clock.date()))});
    api('GetTimeZoneInformation',1,p=>{
        check(p,172,2);byte.fill(0,p,p+172);
        put(p,new Date(clock.date()).getTimezoneOffset());return 0;
    });
    api('SystemTimeToFileTime',2,(s,f)=>{
        check(s,16);check(f,8,2);
        const a=i=>byte[s+2*i]|byte[s+2*i+1]<<8;
        const [y,m,d,H,M,S,ms]=[a(0),a(1),a(3),a(4),a(5),a(6),a(7)];
        if(y<1601||m<1||m>12||d<1||d>31||H>23||M>59||S>59)return 0;
        const t=Date.UTC(y,m-1,d,H,M,S,ms);
        if(!Number.isFinite(t)||new Date(t).getUTCMonth()!==m-1)return 0;
        return counter(f,fileTime(t));
    });
    api('FileTimeToSystemTime',2,(f,s)=>{
        const t=readFileTime(f),ms=Number(t-116444736000000000n)/10000;
        check(s,16,2);
        const d=new Date(ms),y=d.getUTCFullYear();
        if(!Number.isFinite(ms)||y<1601||y>9999)return 0;
        const v=[y,d.getUTCMonth()+1,d.getUTCDay(),d.getUTCDate(),d.getUTCHours(),d.getUTCMinutes(),d.getUTCSeconds(),d.getUTCMilliseconds()];
        for(let i=0;i<8;i++){byte[s+2*i]=v[i];byte[s+2*i+1]=v[i]>>>8}
        return 1;
    });
    api('LocalFileTimeToFileTime',2,(src,dst)=>{
        check(src,8);check(dst,8,2);
        return counter(dst,readFileTime(src)+BigInt(new Date(clock.date()).getTimezoneOffset())*600000000n);
    });
    api('FileTimeToLocalFileTime',2,(src,dst)=>{
        check(src,8);check(dst,8,2);
        return counter(dst,readFileTime(src)-BigInt(new Date(clock.date()).getTimezoneOffset())*600000000n);
    });
    const modules=new Map([['kernel32.dll',KERNEL],['driver.exe',layout.base]]);
    const moduleNames=new Map([[KERNEL,'kernel32.dll'],[layout.base,'driver.exe']]);
    let nextModule=0x50000000;
    function moduleName(p,wide){
        let name=p?string(p,wide).toLowerCase().split('\\').pop():'driver.exe';
        if(!name.includes('.'))name+='.dll';
        return name;
    }
    function loadModule(p,wide){
        const name=moduleName(p,wide);
        if(modules.has(name))return modules.get(name);
        const h=nextModule;nextModule+=0x10000;
        modules.set(name,h);moduleNames.set(h,name);return h;
    }
    for(const flavor of ['A','W']) {
        const wide=flavor==='W';
        api('GetStartupInfo'+flavor,1,p=>{check(p,68,2);byte.fill(0,p,p+68);put(p,68)});
        api('GetModuleHandle'+flavor,1,p=>{
            if(!p)return layout.base;
            const name=moduleName(p,wide);
            if(modules.has(name))return modules.get(name);
            throw Error('Module lookup '+name);
        });
        api('LoadLibrary'+flavor,1,p=>loadModule(p,wide));
    }
    api('FreeLibrary',1,()=>1);
    api('GetProcAddress',2,(handle,p)=>{
        const name=p<65536?'#'+p:string(p);
        if(handle===layout.base) {
            const exp=layout.exports.find(x=>x.name===name || '#'+x.ordinal===name);
            if(!exp){err(127);return 0;}
            return exp.va;
        }
        const dll=moduleNames.get(handle);
        if(!dll)throw Error('Unknown module handle');
        if(!services.has(dll+'!'+name))throw Error('Unresolved dynamic '+dll+'!'+name);
        return register(dll,name);
    });
    for(const kind of ['Fls','Tls']){
        const slots=new Map();
        api(kind+'Alloc',kind==='Fls'?1:0,(callback=0)=>{
            for(let i=0;i<64;i++)if(!slots.has(i)){slots.set(i,{callback,values:new Map()});return i;}
            err(8);return -1;
        });
        api(kind+'GetValue',1,i=>{
            if(!slots.has(i)){err(87);return 0;}
            err(0);return kind==='Tls'?u32(e.fs.value+0xe10+4*i):(slots.get(i).values.get(e.fs.value)??0);
        });
        api(kind+'SetValue',2,(i,v)=>{
            if(!slots.has(i)){err(87);return 0;}
            slots.get(i).values.set(e.fs.value,v);if(kind==='Tls')put(e.fs.value+0xe10+4*i,v);return 1;
        });
        api(kind+'Free',1,i=>{
            if(!slots.has(i)){err(87);return 0;}
            if(slots.get(i).callback && slots.get(i).values.size)throw Error('FLS cleanup callback required');
            if(kind==='Tls')put(e.fs.value+0xe10+4*i,0);
            slots.delete(i);return 1;
        });
    }
    const secret=crypto.getRandomValues(new Uint32Array(1))[0];
    api('EncodePointer',1,v=>v^secret);api('DecodePointer',1,v=>v^secret);
    let next=HEAP;
    const vm=virtualMemory({api,byte,protect,check,put,err,limit:LIMIT,heapEnd:()=>next});
    api('VirtualAlloc',4,(p,size,flags,mode)=>{
        // The Wwise allocator uses PAGE_EXECUTE_READWRITE for its streaming
        // data pool. Only supply ordinary, non-executable guest pages.
        if(mode===0x40&&!p&&flags===0x1000&&u32(e.esp.value)===0x847fea)mode=4;
        return vm.allocate(p,size,flags,mode);
    });
    const heaps=new Map(),free=[];
    function create(flags,initial,max){
        if(max && initial>max)return 0;
        const h=0x332000+heaps.size*32;
        heaps.set(h,{blocks:new Map(),max,used:0});return h;
    }
    const processHeap=create(0,0,0);put(PEB+0x18,processHeap);
    function alloc(h,flags,n){
        const heap=heaps.get(h),size=align(n||1,16);
        if(!heap || (heap.max && heap.used+size>heap.max))return 0;
        const j=free.findIndex(b=>b.size>=size);
        let p;
        if(j===-1){
            if(next+size>vm.ceiling)return 0;
            p=next;next+=size;protect(p,size,3);
        }else{
            p=free[j].p;free[j].size-=size;free[j].p+=size;
            if(!free[j].size)free.splice(j,1);
        }
        if(flags&8)byte.fill(0,p,p+size);
        heap.used+=size;heap.blocks.set(p,size);return p;
    }
    function release(h,flags,p){
        const heap=heaps.get(h),size=heap?.blocks.get(p);
        if(!size)return 0;
        free.push({p,size});heap.blocks.delete(p);heap.used-=size;return 1;
    }
    api('HeapCreate',3,create);api('HeapAlloc',3,alloc);api('HeapFree',3,release);
    api('HeapSize',3,(h,f,p)=>heaps.get(h)?.blocks.get(p)??-1);
    api('HeapReAlloc',4,(h,f,p,n)=>{
        const s=heaps.get(h)?.blocks.get(p);
        if(!s||f&16)return 0;
        const q=alloc(h,f,n);if(!q)return 0;
        byte.copyWithin(q,p,p+Math.min(s,n));release(h,0,p);return q;
    });
    api('GetProcessHeap',0,()=>processHeap);
    const atomic=p=>{check(p,4,2);if(p&3)throw Error('Misaligned interlocked');return p>>>2};
    api('InterlockedIncrement',1,p=>Atomics.add(word,atomic(p),1)+1);
    api('InterlockedDecrement',1,p=>Atomics.sub(word,atomic(p),1)-1);
    api('InterlockedCompareExchange',3,(p,v,x)=>Atomics.compareExchange(word,atomic(p),x,v));
    api('InterlockedExchange',2,(p,v)=>Atomics.exchange(word,atomic(p),v));
    api('InterlockedExchangeAdd',2,(p,v)=>Atomics.add(word,atomic(p),v));
    api('GetStdHandle',1,which=>{
        if([-10,-11,-12].includes(which|0))return 0; // GUI process, no inherited console
        err(87);return -1;
    });
    const env='SystemRoot=C:\\Windows\0TEMP=C:\\Temp\0TMP=C:\\Temp\0USERNAME=Player\0USERPROFILE=C:\\Users\\Player\0';
    for(const suffix of ['A','W']) {
        const wide=suffix==='W';
        api(wide?'GetEnvironmentStringsW':'GetEnvironmentStrings',0,()=>{
            const p=alloc(processHeap,0,(env.length+1)*(wide?2:1));
            if(p)sendText(p,env,wide);return p;
        });
        api('FreeEnvironmentStrings'+suffix,1,p=>release(processHeap,0,p));
        api('GetModuleFileName'+suffix,3,(h,p,n)=>{
            if(h && h!==layout.base)throw Error('Unknown module filename');
            const name='D:\\Driver.exe';
            if(!n)return 0;
            sendText(p,name.slice(0,n-1),wide);
            if(name.length>=n){err(122);return n}
            return name.length;
        });
    }
    api('SetHandleCount',1,n=>n); // Legacy Win32 compatibility
    api('GetACP',0,()=>1252);api('GetOEMCP',0,()=>437);
    api('GetCPInfo',2,(cp,p)=>{
        if(![0,1,1252,437,65001].includes(cp)){err(87);return 0}
        check(p,20,2);byte.fill(0,p,p+20);put(p,cp===65001?4:1);byte[p+4]=63;return 1;
    });
    api('GetUserDefaultLCID',0,()=>0x409);
    api('GetSystemDefaultLCID',0,()=>0x409);
    const encoding=new Map([...new TextDecoder('windows-1252').decode(
        Uint8Array.from({length:256},(_,i)=>i))].map((ch,i)=>[ch,i]));
    api('WideCharToMultiByte',8,(cp,flags,src,n,dst,cap,def,used)=>{
        if(![0,1252,65001].includes(cp))throw Error('Code page '+cp);
        if(n===0xffffffff)n=string(src,true).length+1;
        check(src,n*2);
        const data=new TextDecoder('utf-16le').decode(byte.slice(src,src+2*n));
        let replaced=false;
        const b=cp===65001?new TextEncoder().encode(data):Uint8Array.from(data,c=>{
            if(encoding.has(c))return encoding.get(c);
            replaced=true;return def?byte[check(def,1)]:63;
        });
        if(used)put(check(used,4,2),Number(replaced));
        if(!cap)return b.length;
        if(cap<b.length){err(122);return 0}
        check(dst,b.length,2);byte.set(b,dst);return b.length;
    });
    api('MultiByteToWideChar',6,(cp,flags,src,n,dst,cap)=>{
        if(![0,1252,65001].includes(cp))throw Error('Code page '+cp);
        if(n===0xffffffff)n=string(src).length+1;
        check(src,n);
        const s=new TextDecoder(cp===65001?'utf-8':'windows-1252').decode(byte.slice(src,src+n));
        if(!cap)return s.length;
        if(cap<s.length){err(122);return 0}
        check(dst,2*s.length,2);
        const view=new DataView(byte.buffer);
        for(let i=0;i<s.length;i++)view.setUint16(dst+2*i,s.charCodeAt(i),true);
        return s.length;
    });
    api('IsValidCodePage',1,cp=>Number([1252,437,65001].includes(cp)));
    api('GetStringTypeW',4,(type,p,n,out)=>{
        if(type!==1)throw Error('String classification type '+type);
        if(n===0xffffffff)n=string(p,true).length+1;
        check(p,n*2);check(out,n*2,2);
        const view=new DataView(byte.buffer);
        for(let j=0;j<n;j++){
            const c=String.fromCharCode(view.getUint16(p+2*j,true));
            const mask=(/\p{Lu}/u.test(c)?1:0)|(/\p{Ll}/u.test(c)?2:0)|(/\p{Nd}/u.test(c)?4:0)|
                (/\s/u.test(c)?8:0)|(/[\p{P}\p{S}]/u.test(c)?16:0)|(/\p{Cc}/u.test(c)?32:0)|
                (/[\t\p{Zs}]/u.test(c)?64:0)|(/[0-9A-Fa-f]/.test(c)?128:0)|(/\p{L}/u.test(c)?256:0)|
                (/\p{Cn}/u.test(c)?0:512);
            view.setUint16(out+2*j,mask,true);
        }
        return 1;
    });
    api('LCMapStringW',6,(locale,flags,p,n,out,cap)=>{
        if(flags!==0x100 && flags!==0x200)throw Error('LCMapStringW '+flags);
        if(n===0xffffffff)n=string(p,true).length+1;
        check(p,n*2);
        const v=new DataView(byte.buffer);
        if(!cap)return n;
        if(cap<n){err(122);return 0}
        check(out,n*2,2);
        for(let i=0;i<n;i++){
            const s=String.fromCharCode(v.getUint16(p+2*i,true));
            const t=flags===0x100?s.toLowerCase():s.toUpperCase();
            v.setUint16(out+2*i,(t.length===1?t:s).charCodeAt(0),true);
        }
        return n;
    });
    api('IsProcessorFeaturePresent',1,k=>{
        if(k===0)return 0; // no Pentium FDIV erratum
        if(k===6||k===10)return 1;
        throw Error('Unclassified CPU feature '+k);
    });
    let topFilter=0;
    api('SetUnhandledExceptionFilter',1,fn=>{const prev=topFilter;topFilter=fn;return prev});
    const profile='C:\\Users\\Player';
    const folders=new Map([[5,profile+'\\Documents'],[0x1a,profile+'\\AppData\\Roaming'],
        [0x1c,profile+'\\AppData\\Local'],[0x23,'C:\\ProgramData'],[0x28,profile],
        [0x2e,'C:\\Users\\Public\\Documents']]);
    services.set('shell32.dll!CommandLineToArgvW',{n:2,fn:(cmd,argc)=>{
        const line=string(0x331000,true)||'"D:\\Driver.exe" -offline';
        const args=[];let cur='',q=false;
        for(const ch of line+' '){
            if(ch==='"'){q=!q;continue}
            if(!q&&ch===' '){if(cur){args.push(cur);cur=''}continue}
            cur+=ch;
        }
        if(argc)put(check(argc,4,2),args.length);
        const out=alloc(processHeap,8,4*(args.length+1));
        if(!out)return 0;
        args.forEach((a,i)=>{const p=alloc(processHeap,8,2*(a.length+1));sendText(p,a,true);put(out+4*i,p)});
        put(out+4*args.length,0);return out;
    }});
    api('LocalFree',1,()=>0);
    services.set('shell32.dll!SHGetFolderPathA',{n:5,fn:(hwnd,id,token,flags,p)=>{
        const name=folders.get(id&0xff);if(!name){err(2);return 0x80004005}
        sendText(p,name,false);return 0;
    }});
    for(const suffix of ['A','W']){
        services.set('shell32.dll!ShellExecute'+suffix,{n:6,fn:()=>33});
        services.set('shell32.dll!SHGetSpecialFolderPath'+suffix,{n:4,fn:(window,p,id,create)=>{
            const name=folders.get(id&0xff);
            if(!name)throw Error('Unknown special folder '+id);
            sendText(p,name,suffix==='W');return 1;
        }});
    }
    const objects=new Map();let objNext=0x80000;
    const newObj=(type,data)=>{const h=objNext;objNext+=4;objects.set(h,{type,...data});return h};
    for(const suffix of ['A','W']){
        api('CreateSemaphore'+suffix,4,(attr,initial,max,name)=>{
            if(max<1||initial>max)return 0; // caller inspects GetLastError; keep simple
            return newObj('semaphore',{count:initial,max});
        });
        api('CreateEvent'+suffix,4,(attr,manual,initial,name)=>newObj('event',{manual:!!manual,signaled:!!initial}));
    }
    api('ReleaseSemaphore',3,(h,n,prev)=>{const o=objects.get(h);if(!o||o.type!=='semaphore'||n<0||o.count+n>o.max)return 0;
        if(prev)put(check(prev,4,2),o.count);o.count+=n;return 1});
    api('SetEvent',1,h=>{const o=objects.get(h);if(!o||o.type!=='event')return 0;o.signaled=true;return 1});
    api('ResetEvent',1,h=>{const o=objects.get(h);if(!o||o.type!=='event')return 0;o.signaled=false;return 1});
    const putString=(p,str,wide=false)=>{
        check(p,(str.length+1)*(wide?2:1),2);
        for(let i=0;i<str.length;i++){const v=str.charCodeAt(i);byte[p+(wide?2*i:i)]=v;if(wide)byte[p+2*i+1]=v>>8}
        const z=p+str.length*(wide?2:1);byte[z]=0;if(wide)byte[z+1]=0;
    };
    const shl={
        PathRemoveArgsA:p=>{const s=string(p);let q=false;for(let i=0;i<s.length;i++){
            if(s[i]==='"')q=!q;else if(!q&&s[i]===' '){putString(p,s.slice(0,i));return}}},
        PathUnquoteSpacesA:p=>{let s=string(p).trim();if(s.startsWith('"')&&s.endsWith('"')&&s.length>1)s=s.slice(1,-1);putString(p,s)},
        PathUnquoteSpacesW:p=>{let s=string(p,true).trim();if(s.startsWith('"')&&s.endsWith('"')&&s.length>1)s=s.slice(1,-1);putString(p,s,true)},
        PathRemoveFileSpecA:p=>{const s=string(p),i=s.lastIndexOf('\\');if(i>=0)putString(p,i===2&&s[1]===':'?s.slice(0,3):s.slice(0,i))},
        PathStripPathA:p=>{const s=string(p),i=s.lastIndexOf('\\');if(i>=0)putString(p,s.slice(i+1))},
        PathRemoveBackslashA:p=>{const s=string(p);if(s.endsWith('\\')&&!/^[a-zA-Z]:\\$/.test(s))putString(p,s.slice(0,-1))},
        PathAddBackslashA:p=>{const s=string(p);if(s.endsWith('\\'))return p+s.length;putString(p,s+'\\');return p+s.length+1},
    };
    for(const [name,fn] of Object.entries(shl))
        services.set('shlwapi.dll!'+name,{n:1,fn:p=>{const r=fn(p);return typeof r==='number'?r:undefined}});
    services.set('advapi32.dll!RegOpenKeyExA',{n:5,fn:(h,sub,opt,access,out)=>{
        check(out,4,2);put(out,0);err(2);return 2;
    }});
    services.set('advapi32.dll!RegQueryValueExA',{n:6,fn:()=>{err(2);return 2}});
    services.set('advapi32.dll!GetUserNameA',{n:2,fn:(p,n)=>{
        const sz=u32(check(n,4,2));if(sz){
            check(p,sz,2);const name='Player';const take=Math.min(name.length,sz-1);
            for(let i=0;i<take;i++)byte[p+i]=name.charCodeAt(i);byte[p+take]=0;
            put(n,take+1);
        }
        return 1;
    }});
    services.set('advapi32.dll!RegisterEventSourceA',{n:2,fn:()=>newObj('eventlog',{})});
    services.set('advapi32.dll!DeregisterEventSource',{n:1,fn:h=>{objects.delete(h)}});
    services.set('advapi32.dll!ReportEventA',{n:9,fn:()=>1});
    for(const suffix of ['A','W']) services.set('user32.dll!MessageBox'+suffix,{n:4,fn:(hwnd,text,caption,type)=>{
        const msg=string(text,suffix==='W'),cap=string(caption,suffix==='W');
        console.warn('MessageBox['+type+'] '+cap+': '+msg);
        return 1;
    }});
    const U=(name,n,fn)=>services.set('user32.dll!'+name,{n,fn});
    let mainWnd=0x2001, screenW=1920, screenH=1080, winClass=0xc001, quit=false;
    const winExtra=new Map(),messages=[];
    let windowProc=0,activated=false,interactive=false;
    function queueMessage(id,w,l){
        if(messages.length<256)messages.push([mainWnd,id,w,l,(now()-ns)>>>0,0,0]);
    }
    function peekMessage(out,h,low,high,remove){
        if(interactive&&!activated&&d3d9.stats.presents>=3){
            activated=true;
            queueMessage(0x1c,1,0);queueMessage(6,1,0);queueMessage(7,0,0);
        }
        if(!messages.length||!out)return 0;
        const index=messages.findIndex(([hwnd,id])=>(!h||h===hwnd)&&
            ((!low&&!high)||(id>=low&&id<=high)));
        if(index<0)return 0;
        check(out,28,2);
        messages[index].forEach((v,i)=>put(out+4*i,v));
        if(remove&1)messages.splice(index,1);
        return 1;
    }
    const invokeWindow={};
    U('LoadIconA',2,()=>0x1001);
    U('GetDesktopWindow',0,()=>0x100);
    U('RegisterClassA',1,p=>{check(p,40);windowProc=u32(p+4);return winClass});
    U('UnregisterClassA',2,()=>1);
    U('CreateWindowExA',12,(ex,cls,title,style,x,y,w,h,parent,menu,inst,param)=>{
        mainWnd=0x2001;
        winExtra.set(mainWnd,{w:w||960,h:h||540,style});
        return mainWnd;
    });
    U('DestroyWindow',1,()=>1);
    U('SetWindowLongA',3,(hwnd,idx,val)=>{
        const extra=winExtra.get(hwnd)??winExtra.set(hwnd,{}).get(hwnd);
        const e=extra.extra??={};const prev=e[idx]??0;e[idx]=val;return prev;
    });
    U('GetWindowLongA',2,(hwnd,idx)=>winExtra.get(hwnd)?.extra?.[idx]??0);
    U('SetWindowPos',7,()=>1);
    U('SetRect',5,(p,l,t,r,b)=>{check(p,16,2);put(p,l);put(p+4,t);put(p+8,r);put(p+12,b);return 1});
    U('DefWindowProcA',4,()=>0);
    U('MonitorFromRect',2,()=>0x3001);
    U('GetMonitorInfoA',2,(h,p)=>{
        check(p,40,2);put(p,40);put(p+4,0);put(p+8,0);put(p+12,screenW);put(p+16,screenH);
        put(p+20,0);put(p+24,0);put(p+28,screenW);put(p+32,screenH);put(p+36,1);return 1;
    });
    U('AdjustWindowRect',3,(p,style,menu)=>{
        check(p,16,2);const l=u32(p),t=u32(p+4),r=u32(p+8),b=u32(p+12);
        put(p,l-8);put(p+4,t-31);put(p+8,r+8);put(p+12,b+8);return 1;
    });
    U('ClientToScreen',2,(h,p)=>{check(p,8,2);return 1});
    U('ScreenToClient',2,(h,p)=>{check(p,8,2);return 1});
    U('ClipCursor',1,()=>1);
    U('GetClientRect',2,(h,p)=>{check(p,16,2);const w=winExtra.get(h)?.w??960,hh=winExtra.get(h)?.h??540;
        put(p,0);put(p+4,0);put(p+8,w);put(p+12,hh);return 1});
    const wideBufBuf=(p,n,fn)=>{for(let i=0;i<n;i++){
        const v=byte[p+2*i]|byte[p+2*i+1]<<8;const c=String.fromCharCode(v);const t=fn(c);
        const u=t.length===1?t.charCodeAt(0):v;byte[p+2*i]=u;byte[p+2*i+1]=u>>8}return n};
    U('CharLowerBuffW',2,(p,n)=>wideBufBuf(p,n,c=>c.toLowerCase()));
    U('CharUpperBuffW',2,(p,n)=>wideBufBuf(p,n,c=>c.toUpperCase()));
    U('GetProcessWindowStation',0,()=>0x4001);
    const userObjInfo=(wide)=>(h,idx,p,n,need)=>{
        if(idx===1){const name='WinSta0';const w=wide?2:1,count=Math.min(n,w*(name.length+1));
            for(let i=0;i<name.length&&w*i+1<count;i++){byte[p+w*i]=name.charCodeAt(i);if(wide)byte[p+w*i+1]=0}
            if(count>=w)byte[p+w*Math.min(name.length,Math.floor(count/w)-1)]=0;
            if(need)put(check(need,4,2),w*(name.length+1));return 1}
        if(idx===2){check(p,12,wide?2:1);put(p,0);put(p+4,0);put(p+8,1);if(need)put(need,12);return 1}
        err(87);return 0;
    };
    U('GetUserObjectInformationW',5,userObjInfo(true));
    U('GetUserObjectInformationA',5,userObjInfo(false));
    U('GetSystemMetrics',1,i=>({0:screenW,1:screenH,2:17,3:17,4:23,5:0,6:0,7:0,8:0,9:0,10:0,11:0,12:0,13:0,14:0,15:0,
        16:0,17:0,18:0,19:0,20:17,21:0,22:0,23:0,24:0,25:0,26:0,27:0,28:0,29:0}[i]??0));
    U('UpdateWindow',1,()=>1);
    U('PeekMessageA',5,peekMessage);
    U('GetMessageA',4,(p,h,a,b)=>peekMessage(p,h,a,b,1));
    U('TranslateMessage',1,p=>{
        if(!p)return 0;
        check(p,16);
        const key=u32(p+8);
        if(u32(p+4)===0x100&&([8,13,32].includes(key)||(key>=48&&key<=90)))
            queueMessage(0x102,key,u32(p+12));
        return 1;
    });
    U('DispatchMessageA',1,p=>{
        if(!windowProc||!p)return 0;
        check(p,16);
        if(windowProc<layout.lo||windowProc>=layout.hi)throw Error('Invalid window procedure');
        const sp=e.esp.value>>>0;
        // Tail-call the translated stdcall handler. Its RET 16 restores the
        // exact stack depth of a one-argument DispatchMessageA return.
        check(sp-12,20,2);
        const args=[u32(sp),u32(p),u32(p+4),u32(p+8),u32(p+12)];
        args.forEach((v,i)=>put(sp-12+i*4,v));
        e.esp.value=sp-12;
        return invokeWindow;
    });
    U('PostQuitMessage',1,()=>{quit=true});
    U('GetKeyboardState',1,p=>{check(p,256,2);byte.fill(0,p,p+256);return 1});
    U('keybd_event',4,()=>{});
    U('SetCursor',1,()=>0);
    U('GetParent',1,()=>0);
    U('GetForegroundWindow',0,()=>mainWnd);
    U('GetActiveWindow',0,()=>mainWnd);
    U('GetLastActivePopup',1,h=>h);
    U('ShowWindow',2,()=>1);
    U('SetForegroundWindow',1,()=>1);
    U('BringWindowToTop',1,()=>1);
    U('GetCursorPos',1,p=>{check(p,8,2);put(p,0);put(p+4,0);return 1});
    U('GetAsyncKeyState',1,()=>0);
    U('GetKeyboardLayoutList',2,(n,p)=>0);
    for(const suffix of ['A','W']){
        api('GetVersionEx'+suffix,1,p=>{
            const sz=u32(check(p,4));
            if(sz<284)return 0;
            check(p,284,2);byte.fill(0,p,p+284);
            put(p,sz);put(p+4,6);put(p+8,1);put(p+12,7601);put(p+16,2);
            if(suffix==='A'){const csd='Service Pack 1';for(let i=0;i<csd.length;i++)byte[p+20+i]=csd.charCodeAt(i)}
            else {const csd='Service Pack 1';for(let i=0;i<csd.length;i++){byte[p+20+2*i]=csd.charCodeAt(i);byte[p+20+2*i+1]=0}}
            return 1;
        });
    }
    api('GetVersion',0,()=>0x1db10106);
    const files=installFiles({api,byte,put,u32,err,check,string,sendText,assets,profile,folders,closeExtra:h=>objects.delete(h),signalEvent:h=>{const o=objects.get(h);if(o?.type==='event')o.signaled=true}});
    const d3d9=installD3D9({clock,register,services,alloc,release,processHeap,check,byte,put,u32,string});
    api('GetSystemInfo',1,p=>{
        check(p,36,2);
        // i686, one guest processor, 4 KiB pages and 64 KiB reservations.
        [0,4096,65536,LIMIT-1,3,2,586,65536,0x0b010006].forEach((v,i)=>put(p+4*i,v));
    });
    const guid=p=>Array.from(byte.slice(check(p,16),p+16),v=>v.toString(16).padStart(2,'0')).join('');
    const live=new Map();
    function com(type,iid,count,methods,onRelease){
        const self=alloc(processHeap,8,4*(1+count));
        if(!self)return 0;
        put(self,self+4);live.set(self,{refs:1,type});
        const slots={
            0:['QueryInterface',2,(obj,id,out)=>{
                const g=guid(id);
                put(check(out,4,2),0);
                if(g!==iid && g!=='0000000000000000c000000000000046')return 0x80004002;
                live.get(obj).refs++;put(out,obj);return 0;
            }],
            1:['AddRef',0,obj=>++live.get(obj).refs],
            2:['Release',0,obj=>{
                const refs=--live.get(obj).refs;
                if(refs===0){onRelease?.(obj);live.delete(obj);release(processHeap,0,obj)}
                return refs;
            }],...methods
        };
        for(let j=0;j<count;j++){
            const [name,n,fn]=slots[j]??['slot'+j];
            const token=register(type,name);
            if(fn)services.set(type.toLowerCase()+'!'+name,{n:n+1,fn:(obj,...args)=>{
                if(live.get(obj)?.type!==type)throw Error('Invalid COM pointer '+type);
                return fn(obj,...args);
            }});
            put(self+4+j*4,token);
        }
        return self;
    }
    services.set('ddraw.dll!DirectDrawCreateEx',{n:4,fn:(device,out,id,outer)=>{
        const iid='c05ee6159c3bd211b92f00609797ea5b';
        put(check(out,4,2),0);
        if(outer||device||guid(id)!==iid)return 0x80070057;
        const obj=com('IDirectDraw7',iid,30,{23:['GetAvailableVidMem',3,(obj,caps,total,available)=>{
            // Same software video-memory budget used by the native reference.
            if(caps && u32(check(caps,16))!==0x10000000)throw Error('Unknown DirectDraw memory class');
            if(total)put(check(total,4,2),64*1024*1024);
            if(available)put(check(available,4,2),32*1024*1024);
            return 0;
        }]});
        if(!obj)return 0x8007000e;
        put(out,obj);return 0;
    }});
    const input=installInput({now,services,guid,com,check,byte,u32,put,onKey:(vk,scan,down)=>{
        if(activated)queueMessage(down?0x100:0x101,vk,1|((scan&127)<<16)|((scan&128)<<17)|(down?0:0xc0000000));
    }});
    services.set('iphlpapi.dll!GetAdaptersInfo',{n:2,fn:(data,size)=>{put(check(size,4,2),0);return 232}});
    const ws=(name,n,fn)=>services.set('ws2_32.dll!'+name,{n,fn});
    ws('WSACreateEvent',0,()=>newObj('event',{manual:true,signaled:false}));
    ws('WSACloseEvent',1,h=>objects.get(h)?.type==='event'&&objects.delete(h)?1:0);
    ws('WSAResetEvent',1,services.get('kernel32.dll!ResetEvent').fn);
    ws('WSAGetLastError',0,()=>u32(e.fs.value+0x34));
    ws('WSASetLastError',1,err);
    ws('WSAWaitForMultipleEvents',5,(n,p,all,ms,alert)=>services.get('kernel32.dll!WaitForMultipleObjects').fn(n,p,all,ms));
    let winsock=0;
    ws('WSAStartup',2,(version,p)=>{
        if(![0x101,2,0x102,0x202].includes(version))return 10092;
        check(p,400,2);byte.fill(0,p,p+400);put(p,0x2020000|version);
        sendText(p+4,'Local compatibility layer');sendText(p+261,'Offline');winsock++;return 0;
    });
    ws('WSACleanup',0,()=>{if(winsock){winsock--;return 0}err(10093);return -1});
    const offline=()=>{err(winsock?10050:10093);return -1};
    ws('socket',3,offline);ws('WSASocketA',6,offline);
    const swap=n=>((n&255)<<8)|((n>>>8)&255);
    for(const k of ['ntoh','hton']){
        ws(k+'s',1,swap);ws(k+'l',1,n=>swap(n)<<16|swap(n>>>16));
    }
    ws('gethostname',2,(p,n)=>{
        const name='DRIVER-WEB';
        if(n<=name.length){err(10014);return -1}
        sendText(p,name);return 0;
    });
    ws('gethostbyname',1,p=>{err(11001);return 0});
    ws('getaddrinfo',4,(host,service,hints,out)=>{put(check(out,4,2),0);err(11001);return 11001});
    ws('inet_ntoa',1,addr=>{
        const buf=0x333000;
        sendText(buf,[0,8,16,24].map(k=>addr>>>k&255).join('.'));
        return buf;
    });
    ws('inet_addr',1,p=>{
        const octets=string(p).split('.');
        if(octets.length!==4||octets.some(v=>!/^\d+$/.test(v)||+v>255))return -1;
        return octets.reduce((a,b,i)=>a|(+b<<(8*i)),0);
    });
    for(const suffix of ['A','W']){
        const wide=suffix==='W';
        api('GetLogicalDriveStrings'+suffix,2,(cap,out)=>{
            const data='C:\\\0D:\\\0';
            if(cap<=data.length)return data.length+1;
            sendText(out,data,wide);return data.length;
        });
        api('GetDriveType'+suffix,1,p=>!p||/^[cd]:/i.test(string(p,wide))?3:1);
    }
    const tasks=scheduler({e,byte,layout,api,check,put,u32,err,vm,objects,newObj,register,services,now,clock});
    let slice=0;
    const ole=(name,n,fn)=>services.set('ole32.dll!'+name,{n,fn});
    const apartments=new Map();
    function initializeOLE(reserved,flags){
        if(reserved)return 0x80070057;
        const mode=flags&2,prev=apartments.get(e.fs.value);
        if(prev&&prev.mode!==mode)return 0x80010106;
        if(prev){prev.refs++;return 1}
        apartments.set(e.fs.value,{mode,refs:1});return 0;
    }
    ole('CoInitializeEx',2,initializeOLE);
    ole('CoInitialize',1,p=>initializeOLE(p,2));
    ole('CoUninitialize',0,()=>{
        const ap=apartments.get(e.fs.value);
        if(ap&&!--ap.refs)apartments.delete(e.fs.value);
    });
    const video=movies({now,services,alloc,release,processHeap,byte,check,put,u32,string,assets,codec});
    const sound=directSound({now,com,check,byte,put,u32,alloc,release,processHeap});
    ole('CoCreateInstance',5,(id,outer,flags,iid,out)=>{
        if(!apartments.has(e.fs.value))return 0x800401f0;
        put(check(out,4,2),0);
        if(!outer&&guid(id)==='3fcc0139b584a44fba35aa8172b8a09b'&&guid(iid)===sound.deviceIID){
            const obj=sound.create();if(!obj)return 0x8007000e;
            put(out,obj);return 0;
        }
        throw Error('COM class '+guid(id)+' interface '+guid(iid));
    });
    // Double Fusion network advertising is unavailable offline. Let the guest
    // follow its existing no-advertising path when no engine is installed.
    services.set('dfengine.dll!GetDFEngine',{n:0,fn:()=>com('DFEngine',null,32,{1:['Initialize',2,()=>0x80004005]})});
    // Mirrors native-port's package_tag. The global package can contain
    // MDXN chunks with no graphics provider. Construct the guest's own
    // streamer before processing them so regional model references resolve.
    const packageSite=KERNEL+0x40,packageDone=KERNEL+0x44;
    const city={tags:0,created:0};
    function packageReader(pc){
        const t=tasks.current,sp=e.esp.value>>>0;
        if(pc===packageDone){
            const state=t.reader;
            if(!state||sp!==state.sp||e.eax.value!==state.ptr)throw Error('Unexpected MDXN constructor return');
            put(state.provider,state.ptr);e.ecx.value=state.reader;
            delete t.reader;city.created++;
            return 0x8fb340;
        }
        const reader=e.ecx.value>>>0,i=u32(check(sp+4,4));
        if(u32(check(reader+i*16+8,4))!==0x4e58444d)return 0x8fb340;
        city.tags++;
        const provider=check(reader+0x5b7c-0x558,4,2);
        if(u32(provider))return 0x8fb340;
        if(t.reader||u32(sp)!==0x8579a8||u32(0xbb9700)!==0xf18b5653)throw Error('Unknown MDXN reader');
        const ptr=alloc(processHeap,8,128);
        if(!ptr)throw Error('MDXN allocation failed');
        t.reader={sp,ptr,provider,reader};
        put(check(sp-4,4,2),packageDone);
        e.esp.value=sp-4;e.ecx.value=ptr;
        return 0xbb9700;
    }
    let pc=layout.entry,blocks=0,apiCalls=0,apiMs=0,wasmMs=0,apiCounts,run=e.run;
    let observeFrame,reported=0;
    function countApis(){
        apiCounts=new Map();
        return ()=>{
            const rows=Array.from(apiCounts,([imp,n])=>[imp.key,n]);
            apiCounts=undefined;
            return rows.sort((a,b)=>b[1]-a[1]);
        };
    }
    function report(reason) {
        const n=Math.min(traceCount,128),start=(traceCount-n)&127,trace=[];
        for(let i=Math.max(0,n-12);i<n;i++){const j=(start+i)&127;trace.push([traceName[j],traceRet[j].toString(16)])}
        return {pc:'0x'+pc.toString(16),reason,blocks,apiCalls,apiMs,wasmMs,cold:extra?.stats,scheduler:tasks.stats(),sound:{...sound.stats},video:{...video.stats},graphics:{...d3d9.stats},city:{...city},trace,heapBytes:next-HEAP,
                sp:'0x'+(e.esp.value>>>0).toString(16),fault:e.fault.value,bad:e.bad.value>>>0};
    }
    async function execute(budget=100000){
        const stop=blocks+apiCalls+budget;
        while(blocks+apiCalls<stop){
            if(tasks.blocked||(tasks.threads.length>1&&blocks+apiCalls-slice>=20000)){
                const result=tasks.next(pc);
                if(result.reason)return report(result.reason);
                if(result.delay!==undefined){
                    if(fixed)clock.wake(result.deadline);
                    else await new Promise(r=>setTimeout(r,result.delay));
                    continue;
                }
                pc=result.pc;slice=blocks+apiCalls;
            }
            if(pc===packageSite||pc===packageDone){
                try{pc=packageReader(pc)}catch(error){return report(error.message)}
                continue;
            }
            // Only aligned import tokens are valid. Ordinary block exits
            // avoid both a negative Map lookup and a string-key lookup.
            const slot=(pc-KERNEL-0x1000)>>>0;
            const imp=!(slot&15)&&slot<imports.length*16?imports[slot>>>4]:undefined;
            const t=measure?performance.now():0;
            if(imp){
                if(apiCounts)apiCounts.set(imp,(apiCounts.get(imp)||0)+1);
                const impl=imp.impl??=services.get(imp.key);
                if(!impl)return report('Missing API '+imp.key);
                const sp=e.esp.value>>>0;
                check(sp,4+4*impl.n);
                const ti=traceCount++&127;traceName[ti]=imp.name;traceRet[ti]=u32(sp);
                let out;
                try{
                    switch(impl.n){
                        case 0:out=impl.fn();break;
                        case 1:out=impl.fn(u32(sp+4));break;
                        case 2:out=impl.fn(u32(sp+4),u32(sp+8));break;
                        case 3:out=impl.fn(u32(sp+4),u32(sp+8),u32(sp+12));break;
                        case 4:out=impl.fn(u32(sp+4),u32(sp+8),u32(sp+12),u32(sp+16));break;
                        case 5:out=impl.fn(u32(sp+4),u32(sp+8),u32(sp+12),u32(sp+16),u32(sp+20));break;
                        case 6:out=impl.fn(u32(sp+4),u32(sp+8),u32(sp+12),u32(sp+16),u32(sp+20),u32(sp+24));break;
                        case 7:out=impl.fn(u32(sp+4),u32(sp+8),u32(sp+12),u32(sp+16),u32(sp+20),u32(sp+24),u32(sp+28));break;
                        case 8:out=impl.fn(u32(sp+4),u32(sp+8),u32(sp+12),u32(sp+16),u32(sp+20),u32(sp+24),u32(sp+28),u32(sp+32));break;
                        case 9:out=impl.fn(u32(sp+4),u32(sp+8),u32(sp+12),u32(sp+16),u32(sp+20),u32(sp+24),u32(sp+28),u32(sp+32),u32(sp+36));break;
                        case 10:out=impl.fn(u32(sp+4),u32(sp+8),u32(sp+12),u32(sp+16),u32(sp+20),u32(sp+24),u32(sp+28),u32(sp+32),u32(sp+36),u32(sp+40));break;
                        default:out=impl.fn(...Array.from({length:impl.n},(_,i)=>u32(sp+4+4*i)));
                    }
                    if(out instanceof Promise)out=await out;
                }catch(x){return report(x.message)}
                if(out===invokeWindow){
                    pc=windowProc;apiCalls++;
                    if(measure)apiMs+=performance.now()-t;
                    continue;
                }
                if(out!==undefined)e.eax.value=out;
                pc=u32(sp);e.esp.value=sp+4+impl.n*4;
                apiCalls++;if(measure)apiMs+=performance.now()-t;
                if(observeFrame&&reported!==d3d9.stats.presents){
                    reported=d3d9.stats.presents;
                    observeFrame({frame:reported,blocks,apiCalls,apiMs,wasmMs});
                }
            }else{
                try{pc=run(pc,Math.min(100000,stop-blocks-apiCalls))>>>0}
                catch(x){pc=e.ip.value>>>0;return report(x.message)}
                if(measure)wasmMs+=performance.now()-t;
                const steps=e.steps.value;
                blocks+=steps;tasks.current.blocks+=steps;
                if(e.fault.value)return report('Unsupported instruction');
                if(!steps){
                    if(extra&&await extra.link(pc))continue;
                    return report('Untranslated target');
                }
            }
        }
        return report('Budget');
    }
    return {...cpu,clock,activate(){interactive=true},setRunner(fn){run=fn},
        onFrame(fn){if(!measure)throw Error('Profiling disabled');observeFrame=fn},
        execute,countApis,services,files,input,d3d9,vm,tasks,sound,video};
}
