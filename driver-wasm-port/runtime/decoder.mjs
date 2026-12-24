// Standalone FFmpeg WebAssembly module. Only memory-backed inputs are supported.
export async function decoder(bytes){
    let d;
    const view=()=>new DataView(d.memory.buffer);
    const sizes=(n,p)=>{const v=view();v.setUint32(n,0,true);v.setUint32(p,0,true);return 0};
    const wasi={
        args_sizes_get:sizes,args_get:()=>0,environ_sizes_get:sizes,environ_get:()=>0,
        proc_exit:code=>{throw Error('Decoder exit '+code)},
        clock_time_get:(id,precision,out)=>{
            view().setBigUint64(out,BigInt(Math.floor(id?performance.now():Date.now()))*1000000n,true);return 0;
        },
        fd_seek:()=>8,fd_read:()=>8,fd_close:()=>8,fd_fdstat_get:()=>8,
        fd_write:(fd,vec,n,count)=>{
            let written=0;
            const v=view();for(let i=0;i<n;i++)written+=v.getUint32(vec+8*i+4,true);
            v.setUint32(count,written,true);return 0;
        }
    };
    const env={__main_argc_argv:()=>0,emscripten_notify_memory_growth(){},_tzset_js(){},__syscall_faccessat:()=>-2};
    const module=await WebAssembly.compile(bytes);
    d=new WebAssembly.Instance(module,{env,wasi_snapshot_preview1:wasi}).exports;
    return d;
}

// Convert decoder BGRA to the guest's Y, Cr, Cb, optional alpha layout.
// Each destination may have a different pitch, including edge tiles.
export function planar(src,w,h,dst,planes){
    const [Y,R,B,A]=planes;
    const clip=v=>Math.max(0,Math.min(255,v));
    for(let y=0;y<h;y+=2)for(let x=0;x<w;x+=2){
        let rs=0,gs=0,bs=0,n=0;
        for(let j=y;j<y+2&&j<h;j++){
            for(let k=x;k<x+2&&k<w;k++){
                const i=(j*w+k)*4,b=src[i],g=src[i+1],r=src[i+2];
                dst[Y.p+j*Y.pitch+k]=16+((66*r+129*g+25*b+128)>>8);
                if(A)dst[A.p+j*A.pitch+k]=src[i+3];
                rs+=r;gs+=g;bs+=b;n++;
            }
        }
        dst[R.p+(y>>1)*R.pitch+(x>>1)]=clip(128+Math.round((112*rs-94*gs-18*bs)/(256*n)));
        dst[B.p+(y>>1)*B.pitch+(x>>1)]=clip(128+Math.round((-38*rs-74*gs+112*bs)/(256*n)));
    }
}
