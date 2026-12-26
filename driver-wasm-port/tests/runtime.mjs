import {boot} from './host.mjs';
import {translate,uniforms} from '../runtime/sm3.mjs';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const cpu=await boot();
const {e,services,byte,word,protect}=cpu;
function call(name,...args){
    const op=services.get('kernel32.dll!'+name);
    assert(op,name);
    assert.equal(args.length,op.n,name);
    return op.fn(...args);
}
const heap=call('GetProcessHeap');
const alloc=n=>call('HeapAlloc',heap,8,n);
const p=alloc(4096),count=p+2048,buf=p+1024;
assert(p);
assert.equal(call('HeapSize',heap,0,p),4096);
assert.throws(()=>protect(0x400000,4096,7));
assert.equal(word[(e.fs.value+0x18)>>>2],e.fs.value);
assert.equal(word[(e.fs.value+0x30)>>>2],0x310000);
for(const k of ['Tls','Fls']){
    const slot=call(k+'Alloc',...k==='Fls'?[0]:[]);
    assert.equal(call(k+'GetValue',slot),0);
    assert.equal(call(k+'SetValue',slot,0xbeef),1);
    assert.equal(call(k+'GetValue',slot),0xbeef);
    assert.equal(call(k+'Free',slot),1);
    assert.equal(call(k+'GetValue',slot),0);assert.equal(call('GetLastError'),87);
}
call('InitializeCriticalSection',p);
call('EnterCriticalSection',p);call('EnterCriticalSection',p);
assert.equal(word[(p+8)/4],2);
call('LeaveCriticalSection',p);call('LeaveCriticalSection',p);
assert.throws(()=>call('LeaveCriticalSection',p));
call('DeleteCriticalSection',p);
assert.equal(call('InterlockedIncrement',count),1);
assert.equal(call('InterlockedCompareExchange',count,37,1),1);
assert.equal(word[count/4],37);
function str(s){
    byte.set(Buffer.from(s+'\0'),p);
    return p;
}
const kernel=call('GetModuleHandleA',str('kernel32.dll'));
const token=call('GetProcAddress',kernel,str('GetLastError'));
assert(token);assert.equal(token,call('GetProcAddress',kernel,str('GetLastError')));
const open=(name,access=0x80000000,mode=3)=>call('CreateFileA',str(name),access,1,0,mode,0,0);
assert.equal(open('D:\\Driver.exe',0x40000000,2),-1);
assert.equal(call('GetLastError'),5);
const h=open('dRIVEr.ExE');
assert(h>0);
const file=readFileSync('../Driver.exe');
assert.equal(call('GetFileSize',h,0),file.length);
const attr=(name,level=0)=>call('GetFileAttributesExA',str(name),level,buf);
assert.equal(attr('Driver.exe'),1);
assert.equal(word[buf/4],32);
assert.equal(word[buf/4+8],file.length);
assert.equal(attr('Install'),1);
assert.equal(word[buf/4],16);
assert.equal(word[buf/4+8],0);
assert.equal(attr('missing.tmp'),0);
assert.equal(call('GetLastError'),2);
assert.equal(attr('Install',1),0);
assert.equal(call('GetLastError'),87);
assert.equal(call('CreateDirectoryA',str('C:\\Users'),0),0);
assert.equal(call('GetLastError'),183);
assert.equal(call('SetFilePointer',h,(-7)>>>0,0,2),file.length-7);
assert.equal(await call('ReadFile',h,buf,64,count,0),1);
assert.equal(word[count/4],7);
assert.deepEqual(Buffer.from(byte.slice(buf,buf+7)),file.subarray(-7));
assert.equal(await call('ReadFile',h,buf,64,count,0),1);assert.equal(word[count/4],0);
assert.equal(call('CloseHandle',h),1);
const dir='C:\\Users\\Player\\Documents\\test';
assert.equal(call('CreateDirectoryA',str(dir),0),1);
const target=dir+'\\local.sav',sav=open(target,0x40000000,2);
assert(sav>0);assert.equal(call('WriteFile',sav,buf,7,count,0),1);
call('CloseHandle',sav);
const saved=open(target);
byte.fill(0,buf,buf+16);
assert.equal(await call('ReadFile',saved,buf,16,count,0),1);
assert.deepEqual(Buffer.from(byte.slice(buf,buf+7)),file.subarray(-7));
call('CloseHandle',saved);
assert.equal(call('HeapFree',heap,0,p),1);
assert.equal(call('HeapFree',heap,0,p),0);
const clean=await boot();
const obj=p=>clean.d3d9.objects.get(p)?.data;
const programs=new Set();
let movies=0;
clean.video.attach(clean.d3d9.video);
clean.d3d9.attach({
    fill(){},clear(){},stretch(){},present(){},
    indexed(d){
        const fx=obj(d.activeEffect);
        if(!fx?.vs||!fx.ps)return;
        const shader=k=>new Uint32Array(clean.byte.buffer,fx[k],fx[k+'Bytes']/4);
        if(fx.length===4604){
            assert.deepEqual(d.textures.slice(0,4).map(p=>obj(p)?.format),[50,50,50,50]);
            movies++;
        }
        if(programs.has(fx.length))return;
        const vs=shader('vs'),ps=shader('ps');
        const t=translate(vs,ps,obj(d.vdecl).elems,d.streams.map(s=>s.stride));
        assert(t.code.includes('@vertex')&&t.code.includes('@fragment'));
        assert(t.buffers[0].attributes.length>=2);
        if(fx.length===4604)assert.deepEqual(t.samplers.map(s=>s.slot),[0,1,2,3]);
        if(t.vc.size)assert(uniforms(vs,fx.byName)().every(Number.isFinite));
        if(t.pc.size)assert(uniforms(ps,fx.byName)().every(Number.isFinite));
        programs.add(fx.length);
    }
});
const report=await clean.execute(60000000);
assert(programs.size>=3&&movies>0,JSON.stringify(report));
assert.equal(report.reason,'Budget',JSON.stringify(report));
assert.equal(report.fault,0);
assert(report.blocks>50000000&&report.apiCalls>100000);
assert(report.video.decoded>0&&report.graphics.draws>0);
assert(report.scheduler.switches>0&&report.scheduler.threads.length>1);
assert(report.sound.pcmBytes>0);
console.log('Runtime checks passed. Current frontier',report.pc,report.reason,report.blocks,report.apiCalls);

// Model detail is a guarded, single application to guest data.
const {lowerModelDetail}=await import('../runtime/detail.mjs');
const scratch=new Uint32Array(0x1100000/4),pages=new Uint8Array(scratch.byteLength/4096);
const mock={word:scratch,pages};
const root=0x20000,scene=0x30000,tables=0x40f00;
pages.fill(3);
scratch[0xfe7228/4]=root;
scratch[(root+0x334)/4]=scene;
scratch[(scene+0x10)/4]=tables;
const thresholds=new Float32Array(scratch.buffer,tables+200,75);
const originals=[.026697,.00643125,.00511777,.000068,0,.03,.01,.00025,0,0,.03,.01,.0005,0,0];
originals.forEach((x,i)=>thresholds[i*5]=x);
thresholds[70]=1;
assert(!lowerModelDetail(mock));
assert.equal(thresholds[0],Math.fround(originals[0]));
thresholds[70]=0;
pages[0x41]=1;
assert(!lowerModelDetail(mock));
pages[0x41]=3;
assert(lowerModelDetail(mock));
assert(!lowerModelDetail(mock));
originals.forEach((x,i)=>assert.equal(thresholds[i*5],Math.fround(x*8)));
