// Cooperative scheduling at lifted block boundaries. A host call and every
// individual guest instruction run to completion before we switch stacks.
import {regs} from './core.mjs';
const state=[...regs,'fs','cw','sw','depth','mxcsr'];
const infinite=0xffffffff;
export function scheduler({e,byte,layout,api,check,put,u32,err,vm,objects,newObj,register,services,now=()=>performance.now(),clock}){
    const threads=[],locks=new Map();
    let current,rotations=0,waits=0,elapsed=0;
    const stats=()=>({current:current.id,switches:rotations,waits,elapsed,
        threads:threads.map(t=>({id:t.id,start:t.start.toString(16),suspended:t.suspended,
            blocks:t.blocks,waiting:t.wait?.reason,exit:t.exit}))});
    function init(id,start,teb,esp,suspended){
        const t={type:'thread',id,start,teb,pc:start,suspended,blocks:0,wait:null,exit:undefined,
            xmm:new Uint8Array(128),fp:new Uint8Array(64),saved:{fs:teb,esp,flags:514,cw:895,mxcsr:8064}};
        threads.push(t);
        return t;
    }
    current=init(1,layout.entry,e.fs.value,e.esp.value,0);
    function save(t,pc){
        t.pc=pc;
        if(e.saveThread)return e.saveThread(t);
        for(const k of state)t.saved[k]=e[k].value;
        e.saveXmm();
        t.xmm.set(byte.subarray(1024,1152));t.fp.set(byte.subarray(2048,2112));
    }
    function restore(t){
        current=t;
        if(e.restoreThread)return e.restoreThread(t);
        for(const k of state)e[k].value=t.saved[k]??0;
        byte.set(t.xmm,1024);byte.set(t.fp,2048);e.loadXmm();
    }
    const end=register('runtime','ThreadReturn');
    function exit(code){
        current.exit=code;current.wait=null;
        for(const obj of objects.values())if(obj.type==='mutex'&&obj.owner===current.id){
            obj.owner=0;obj.depth=0;obj.abandoned=true;
        }
    }
    services.set('runtime!ThreadReturn',{n:0,fn:()=>exit(e.eax.value>>>0)});
    api('CreateThread',6,(attr,stack,start,param,flags,tid)=>{
        const reserve=Math.ceil(Math.max(stack,layout.stackReserve)/65536)*65536;
        const region=vm.allocate(0,reserve+65536,0x3000,4);
        if(!region)return 0;
        const teb=region,top=region+65536+reserve,esp=top-0x100,vector=teb+4096;
        const thread=init(threads.length+1,start,teb,esp,(flags&4)?1:0);
        put(teb,0xffffffff);put(teb+4,top);put(teb+8,region+65536);put(teb+0x18,teb);
        put(teb+0x20,1);put(teb+0x24,thread.id);put(teb+0x2c,vector);put(teb+0x30,0x310000);
        put(vector,vector+4096);
        byte.copyWithin(vector+4096,layout.tls.start,layout.tls.end);
        put(esp,end);put(esp+4,param);
        if(tid)put(check(tid,4,2),thread.id);
        const h=newObj('thread',{});objects.set(h,thread);
        return h;
    });
    api('ExitThread',1,exit);
    api('GetExitCodeThread',2,(h,p)=>{
        const o=objects.get(h);if(o?.type!=='thread')return 0;
        put(check(p,4,2),o.exit??259);return 1;
    });
    api('SetThreadPriority',2,(h,pri)=>{
        const t=h===0xfffffffe?current:objects.get(h);
        if(t?.type!=='thread')return 0;
        t.priority=pri|0;return 1;
    });
    api('ResumeThread',1,h=>{
        const t=objects.get(h);if(t?.type!=='thread')return -1;
        const prev=t.suspended;if(prev)t.suspended--;return prev;
    });
    api('SuspendThread',1,h=>{
        const t=objects.get(h);if(t?.type!=='thread')return -1;
        return t.suspended++;
    });
    function park(reason,tryNow,ms,timeout=258){
        const deadline=ms===infinite?Infinity:now()+ms;
        current.wait={reason,tryNow,deadline,timeout};waits++;
    }
    const sleep=ms=>park('sleep',()=>null,ms,0);
    api('Sleep',1,sleep);
    api('SleepEx',2,(ms,alert)=>sleep(ms));
    api('SwitchToThread',0,()=>park('yield',()=>1,0,0));
    const available=(o,id)=>o.type==='event'?o.signaled:o.type==='semaphore'?o.count>0:
        o.type==='thread'?o.exit!==undefined:o.type==='mutex'&&(!o.owner||o.owner===id);
    function take(o,id){
        if(o.type==='semaphore')o.count--;
        if(o.type==='event'&&!o.manual)o.signaled=false;
        if(o.type==='mutex'){o.owner=id;o.depth++;o.abandoned=false}
    }
    function wait(handles,all,ms){
        const id=current.id,list=handles.map(h=>objects.get(h));
        if(list.some(o=>!o)){err(6);return -1}
        const attempt=()=>{
            const i=list.findIndex(o=>available(o,id));
            if(i<0||all&&!list.every(o=>available(o,id)))return null;
            const group=all?list:[list[i]];
            const status=(group.some(o=>o.abandoned)?128:0)+(all?0:i);
            group.forEach(o=>take(o,id));return status;
        };
        const result=attempt();
        if(result!==null){current.polls=0;return result}
        if(!ms){
            // At startup the main thread spins on a zero-timeout poll and
            // QPC while all helper threads sleep. A repeated unsuccessful
            // poll is an idle wait. Never turn the poll into a success.
            if(clock?.fixed&&handles.length===1){
                const key=handles[0],time=now();
                current.polls=current.pollKey===key&&current.pollTime===time?current.polls+1:1;
                current.pollKey=key;current.pollTime=time;
                if(current.polls>=64&&threads.every(t=>t===current||t.suspended||t.exit!==undefined||t.wait)){
                    current.polls=0;
                    return park('idle poll',()=>null,1,258);
                }
            }
            return 258;
        }
        park('wait '+handles.map(h=>h.toString(16)).join(','),attempt,ms);
    }
    api('WaitForSingleObject',2,(h,ms)=>wait([h],false,ms));
    function waitMultiple(n,p,all,ms){
        if(!n||n>64){err(87);return -1}
        check(p,n*4);return wait(Array.from({length:n},(_,i)=>u32(p+4*i)),!!all,ms);
    }
    api('WaitForMultipleObjects',4,waitMultiple);
    // The cooperative runtime has no queued user APCs. Alertable waits
    // can still return a signaled handle, an abandoned mutex or timeout.
    api('WaitForMultipleObjectsEx',5,waitMultiple);
    for(const suffix of ['A','W'])api('CreateMutex'+suffix,3,(attr,owner,name)=>
        newObj('mutex',{owner:owner?current.id:0,depth:owner?1:0}));
    api('ReleaseMutex',1,h=>{
        const o=objects.get(h);
        if(o?.type!=='mutex'||o.owner!==current.id){err(288);return 0}
        if(!--o.depth)o.owner=0;return 1;
    });
    function initLock(p,count=0){
        check(p,24,2);byte.fill(0,p,p+24);put(p+4,-1);put(p+20,count);
        locks.set(p,{owner:0,depth:0});return 1;
    }
    function acquire(p,id){
        const lock=locks.get(p);
        if(!lock)throw Error('Uninitialized critical section '+p.toString(16));
        if(lock.owner&&lock.owner!==id)return null;
        lock.owner=id;lock.depth++;
        put(p+4,lock.depth-1);put(p+8,lock.depth);put(p+12,id);return 1;
    }
    api('InitializeCriticalSectionAndSpinCount',2,initLock);
    api('InitializeCriticalSection',1,p=>{initLock(p)});
    api('TryEnterCriticalSection',1,p=>acquire(p,current.id)??0);
    api('EnterCriticalSection',1,p=>{
        const id=current.id;
        if(!acquire(p,id))park('critical section '+p.toString(16),()=>acquire(p,id),infinite);
    });
    api('LeaveCriticalSection',1,p=>{
        const lock=locks.get(p);
        if(lock?.owner!==current.id)throw Error('Unowned critical section');
        if(!--lock.depth)lock.owner=0;
        put(p+4,lock.depth-1);put(p+8,lock.depth);put(p+12,lock.owner);
    });
    api('DeleteCriticalSection',1,p=>{
        if(locks.get(p)?.depth!==0)throw Error('Invalid critical section');
        locks.delete(p);
    });
    function next(pc){
        const start=performance.now(),guest=now();
        save(current,pc);
        const index=threads.indexOf(current);
        let deadline=Infinity;
        for(let i=1;i<=threads.length;i++){
            const t=threads[(index+i)%threads.length];
            if(t.suspended||t.exit!==undefined)continue;
            if(t.wait){
                let status=t.wait.tryNow();
                if(status===null&&guest>=t.wait.deadline)status=t.wait.timeout;
                if(status===null){deadline=Math.min(deadline,t.wait.deadline);continue}
                t.saved.eax=status;t.wait=null;
            }
            if(t!==current)rotations++;
            restore(t);elapsed+=performance.now()-start;
            return {pc:t.pc};
        }
        if(deadline<Infinity)return {deadline,delay:Math.min(25,Math.max(0,deadline-guest))};
        return {reason:threads.every(t=>t.exit!==undefined)?'All threads returned':'No runnable threads'};
    }
    return {stats,next,threads,get current(){return current},
        get blocked(){return !!(current.suspended||current.wait||current.exit!==undefined)}};
}
