// One writer and one reader per queue. Publish after the final byte is copied.
const capacity=512, words=6;
const events=['reset','key','button','move'];
export function inputRing(buffer=new SharedArrayBuffer(4*(2+capacity*words))){
    const queue=new Int32Array(buffer);
    function push(m){
        const kind=events.indexOf(m.kind);
        if(kind<0)return false;
        const w=Atomics.load(queue,0),next=(w+1)%capacity;
        if(next===Atomics.load(queue,1))return false;
        queue.set([kind,m.scan||m.index||0,m.vk,+m.down,m.dx||m.wheel,m.dy],2+w*words);
        if(m.wheel)queue[2+w*words+2]=1;
        Atomics.store(queue,0,next);
        return true;
    }
    function drain(apply){
        let r=Atomics.load(queue,1);
        while(r!==Atomics.load(queue,0)){
            const i=2+r*words,k=queue[i];
            apply({kind:events[k],scan:queue[i+1],index:queue[i+1],vk:queue[i+2],down:!!queue[i+3],
                dx:queue[i+2]?0:queue[i+4],dy:queue[i+5],wheel:queue[i+2]?queue[i+4]:0});
            r=(r+1)%capacity;
            Atomics.store(queue,1,r);
        }
    }
    return {buffer,push,drain};
}
export const slotSize=64<<20;
export function frameQueue(buffer=new SharedArrayBuffer(64+slotSize*2)){
    const flags=new Int32Array(buffer,0,16);
    const slots=[0,1].map(i=>new Uint8Array(buffer,64+i*slotSize,slotSize));
    function acquire(index){
        while(true){
            const size=Atomics.load(flags,index);
            const error=Atomics.load(flags,2);
            if(error)throw Error(error<0?'_submit returned '+error:'Renderer stopped');
            if(!size)return slots[index];
            if(Atomics.wait(flags,index,size,30000)==='timed-out')throw Error('Renderer timed out');
        }
    }
    function stop(code){
        Atomics.store(flags,2,code);
        // Change the waited-on value before notifying so a concurrent
        // acquire cannot sleep through the stop between its check and wait.
        for(let i=0;i<slots.length;i++){
            Atomics.store(flags,i,-1);
            Atomics.notify(flags,i);
        }
    }
    return {buffer,flags,slots,acquire,stop};
}
