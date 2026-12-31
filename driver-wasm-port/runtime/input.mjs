// DirectInput offsets for the PC keyboard, relative mouse and XInput controller 0.
export function installInput({now=()=>performance.now(),services,guid,com,check,byte,u32,put,onKey}){
    const scan=new Uint8Array(256),vk=new Uint8Array(256),buttons=new Uint8Array(8);
    const motion=new Int32Array(3),devices=new Map();
    let seq=0,pad=null,packet=0,enabled=true;
    const view=new DataView(byte.buffer);
    function emit(kind,offset,value) {
        const item=[offset,value,now()>>>0,++seq,0];
        for(const d of devices.values()){
            if(!d.acquired||d.kind!==kind||!d.capacity||offset>=d.size)continue;
            if(d.queue.length>=d.capacity){d.queue.shift();d.lost=true}
            d.queue.push(item);
        }
    }
    function input(m){
        if(m.kind==='key'){
            const value=m.down?128:0;
            if(m.vk)vk[m.vk]=value;
            if(m.scan && scan[m.scan]!==value){scan[m.scan]=value;emit('keyboard',m.scan,value);onKey?.(m.vk,m.scan,m.down)}
        }else if(m.kind==='move'){
            [m.dx,m.dy,m.wheel].forEach((x,i)=>{if(x){motion[i]+=x;emit('mouse',i*4,x)}});
        }else if(m.kind==='button'){
            const val=m.down?128:0;
            if(buttons[m.index]!==val){buttons[m.index]=val;emit('mouse',12+m.index,val)}
        }else if(m.kind==='pad'){
            pad=m.state;packet++;
        }else if(m.kind==='reset'){
            scan.forEach((v,i)=>{if(v)emit('keyboard',i,0)});
            buttons.forEach((v,i)=>{if(v)emit('mouse',12+i,0)});
            scan.fill(0);vk.fill(0);buttons.fill(0);motion.fill(0);pad=null;
        }
    }
    const api=(dll,name,n,fn)=>services.set(dll+'.dll!'+name,{n,fn});
    api('user32','GetKeyboardState',1,p=>{byte.set(vk,check(p,256,2));return 1});
    api('user32','GetAsyncKeyState',1,k=>vk[k]?0xffff8000:0);
    const bad=0x80070057,missing=0x8007001e,unacquired=0x8007000c;
    const iid='308079bf3a48a24daa995d64ed369700';
    const kindOf=p=>({0x6f1d2b61:'keyboard',0x6f1d2b60:'mouse'})[u32(check(p,16))];
    const methods={
        6:['SetProperty',2,(s,key,p)=>{
            const d=devices.get(s);
            if(key===1){check(p,20);d.capacity=Math.min(4096,u32(p+16));d.queue.length=0}
            else if(key!==2)throw Error('DirectInput property '+key);
            return 0;
        }],
        7:['Acquire',0,s=>{const d=devices.get(s);if(d.acquired)return 1;d.acquired=true;return 0}],
        8:['Unacquire',0,s=>{const d=devices.get(s);d.acquired=false;d.queue.length=0;return 0}],
        9:['GetDeviceState',2,(s,n,p)=>{
            const d=devices.get(s);
            if(!d.acquired)return unacquired;
            if(n!==d.size)return bad;
            check(p,n,2);
            if(d.kind==='keyboard')byte.set(scan,p);
            else{
                for(let i=0;i<3;i++)put(p+4*i,motion[i]);
                byte.set(buttons.subarray(0,n-12),p+12);motion.fill(0);
            }
            return 0;
        }],
        10:['GetDeviceData',4,(s,stride,out,count,flags)=>{
            const d=devices.get(s);
            if(!d.acquired)return unacquired;
            if(stride!==20&&stride!==16)return bad;
            const n=Math.min(u32(check(count,4,2)),d.queue.length);
            if(out&&n){
                check(out,n*stride,2);
                for(let i=0;i<n;i++)for(let j=0;j<stride/4;j++)put(out+i*stride+4*j,d.queue[i][j]);
            }
            const lost=d.lost;
            if(!(flags&1)){d.queue.splice(0,n);d.lost=false}
            put(count,n);return lost?1:0;
        }],
        11:['SetDataFormat',1,(s,p)=>{
            const d=devices.get(s),n=u32(check(p,24)+12);
            if(d.kind==='keyboard'?n!==256:n!==16&&n!==20)throw Error('DirectInput format '+n);
            d.size=n;return 0;
        }],
        13:['SetCooperativeLevel',2,(s,wnd,flags)=>{Object.assign(devices.get(s),{wnd,flags});return 0}],
        25:['Poll',0,s=>devices.get(s).acquired?1:unacquired]
    };
    api('dinput8','DirectInput8Create',5,(h,version,id,out,outer)=>{
        put(check(out,4,2),0);
        if(version!==0x800||guid(id)!==iid||outer)return bad;
        const obj=com('IDirectInput8A',iid,11,{
            3:['CreateDevice',3,(s,id,dst,outer)=>{
                put(check(dst,4,2),0);
                const kind=kindOf(id);
                if(!kind||outer)return missing;
                const device=com('IDirectInputDevice8A','328079bf3a48a24daa995d64ed369700',32,methods,
                    obj=>devices.delete(obj));
                if(!device)return 0x8007000e;
                devices.set(device,{kind,size:0,queue:[],capacity:0,lost:false,acquired:false});
                put(dst,device);return 0;
            }],
            4:['EnumDevices',4,(s,cls,callback,context,flags)=>{
                // Browser controllers are exposed through XInput exclusively.
                if(cls!==4&&cls!==0x14)throw Error('DirectInput enumeration class '+cls);
                return 0;
            }],
            5:['GetDeviceStatus',1,(s,id)=>kindOf(id)?0:missing]
        });
        if(!obj)return 0x8007000e;
        put(out,obj);return 0;
    });
    const xinput=(name,ordinal,n,fn)=>{
        api('xinput1_3',name,n,fn);api('xinput1_3','#'+ordinal,n,fn);
    };
    xinput('XInputGetState',2,2,(user,p)=>{
        if(user||!pad)return 1167;
        check(p,16,2);put(p,packet);
        byte.fill(0,p+4,p+16);
        if(enabled){
            view.setUint16(p+4,pad[0],true);byte[p+6]=pad[1];byte[p+7]=pad[2];
            for(let i=0;i<4;i++)view.setInt16(p+8+2*i,pad[3+i],true);
        }
        return 0;
    });
    xinput('XInputGetCapabilities',4,3,(user,flags,p)=>{
        if(user||!pad)return 1167;
        check(p,20,2);byte.fill(0,p,p+20);byte[p]=byte[p+1]=1;
        view.setUint16(p+4,0xf3ff,true);byte.fill(255,p+6,p+16);return 0;
    });
    xinput('XInputSetState',3,2,(user,p)=>!user&&pad?50:1167);
    api('xinput1_3','XInputEnable',1,on=>{enabled=!!on});
    return {input,devices,scan,vk};
}
