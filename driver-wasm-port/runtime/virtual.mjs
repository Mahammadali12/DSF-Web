// Sparse, non-executable reservations for the game's allocator. Reserved pages
// remain inaccessible until committed. Never release PE, heap or runtime memory.
export function virtualMemory({api,byte,protect,check,put,err,limit,heapEnd}){
    const regions=new Map(),page=4096,granularity=65536;
    const down=(n,a)=>Math.floor(n/a)*a,up=(n,a)=>Math.ceil(n/a)*a;
    let ceiling=limit;
    const fail=code=>{err(code);return 0};
    function lookup(p,end){
        for(const r of regions.values())if(p>=r.base&&end<=r.end)return r;
    }
    const modes={1:0,2:1,4:3};
    function change(r,start,end,mode,commit){
        const first=(start-r.base)/page,last=(end-r.base)/page;
        if(!commit&&r.state.subarray(first,last).includes(0))return fail(487);
        r.state.fill(mode,first,last);
        protect(start,end-start,modes[mode]);return 1;
    }
    function allocate(p,size,flags,mode){
        if(!size||!(flags&0x3000)||flags&~0x103000)return fail(87);
        if(!(mode in modes))return fail(5);
        const reserve=!!(flags&0x2000)||!p;
        let start=down(p,reserve?granularity:page),end=up(p+size,page),r;
        if(reserve){
            if(!p){
                let top=limit;
                for(const region of [...regions.values()].sort((a,b)=>b.base-a.base)){
                    if(down(top-end,granularity)>=region.end)break;
                    top=region.base;
                }
                start=down(top-end,granularity);end+=start;
            }
            if(start<heapEnd()||end>limit)return fail(8);
            for(const old of regions.values())if(start<old.end&&end>old.base)return fail(487);
            r={base:start,end,state:new Uint8Array((end-start)/page)};
            regions.set(start,r);ceiling=Math.min(ceiling,start);
        }else r=lookup(start,end);
        if(!r)return fail(487);
        if(flags&0x1000)change(r,start,end,mode,true);
        return start;
    }
    api('VirtualAlloc',4,allocate);
    api('VirtualFree',3,(p,size,flags)=>{
        const r=lookup(p,p+size);
        if(!r)return fail(487);
        if(flags===0x8000){
            if(size||p!==r.base)return fail(87);
            regions.delete(p);ceiling=Math.min(limit,...regions.keys());
        }else if(flags!==0x4000||(!size&&p!==r.base))return fail(87);
        const start=down(p,page),end=size?up(p+size,page):r.end;
        const first=(start-r.base)/page,last=(end-r.base)/page;
        // Avoid touching never-committed pages in a large reservation.
        for(let i=first;i<last;i++)if(r.state[i]){
            byte.fill(0,r.base+i*page,r.base+(i+1)*page);r.state[i]=0;
        }
        protect(start,end-start,0);return 1;
    });
    api('VirtualProtect',4,(p,size,mode,out)=>{
        const start=down(p,page),end=up(p+size,page);
        const r=lookup(start,end);
        if(!r||!size||!(mode in modes))return fail(87);
        const old=r.state[(start-r.base)/page];
        check(out,4,2);
        if(!change(r,start,end,mode,false))return 0;
        put(out,old);return 1;
    });
    return {regions,allocate,get ceiling(){return ceiling}};
}
