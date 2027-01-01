// Three full-recompile entries. Returning zero before any state change
// selects the original fused body. Alternate entries always use its router.
#pragma once
#ifdef __wasm__
#include <wasm_simd128.h>
#endif

static inline void leafReturn(Thread *t,U src){
#ifndef __wasm__
    // Only the native differential loader defines these counters.
    extern U leaf_hits[3] __attribute__((weak));
    if(leaf_hits)__atomic_fetch_add(&leaf_hits[src==0x40865a?0:src==0x40b1b2?1:2],1,__ATOMIC_RELAXED);
#endif
    CPU *c=&t->cpu;
    t->source=src;
    c->eip=MR32(c->esp);
    c->esp+=4;
}

// Four integer lanes selected bit by bit. Snapshot all inputs before
// storing so input/output aliases work. Keep saved registers and scratch
// words observable, including to callers reading below ESP.
int blend4(Thread *t){
    CPU *c=&t->cpu;
    U sp=c->esp,out=MR32(sp+4),mask=MR32(sp+8),a=MR32(sp+12),b=MR32(sp+16);
    // Exclude the callee's spill area and any address that could wrap.
    if(sp<48 || sp>UINT32_MAX-20 || out>UINT32_MAX-15 || mask>UINT32_MAX-15 ||
       a>UINT32_MAX-15 || b>UINT32_MAX-15 ||
       out-(sp-47)<47 || mask-(sp-47)<47 || a-(sp-47)<47 || b-(sp-47)<47)return 0;
    typedef U Lanes __attribute__((vector_size(16)));
    Lanes x,y,m,z;
    __builtin_memcpy(&x,g_mem+a,16);
    __builtin_memcpy(&y,g_mem+b,16);
    __builtin_memcpy(&m,g_mem+mask,16);
#ifdef __wasm__
    z=(Lanes)wasm_v128_bitselect((v128_t)y,(v128_t)x,(v128_t)m);
#else
    z=(y&m)|(x&~m);
#endif
    MR32(sp-20)=c->ebx; MR32(sp-24)=c->ebp;
    MR32(sp-28)=c->esi; MR32(sp-32)=c->edi;
    __builtin_memcpy(g_mem+sp-16,&y,16);
    __builtin_memcpy(g_mem+out,&z,16);
    c->eax=out;c->ecx=z[0];c->edx=z[1];
    FLAGS_ADD_M((sp-16),16u,sp,32,0x3fu);
    leafReturn(t,0x40865a);
    return 1;
}

static inline int freeStack(Thread *t,U count){
    U top=t->cpu.top;
    return !(((t->x87_busy<<8)|t->x87_busy) >> (top+8-count) & ((1u<<count)-1));
}

// Keep the original extended intermediate and the second x87 rounding
// before the binary32 store. Reads and writes alternate even on aliases.
int inverseRoots(Thread *t){
    CPU *c=&t->cpu;
    U out=MR32(c->esp+4),in=MR32(c->esp+8);
    if((c->fcw&63)!=63 || !freeStack(t,3))return 0;
    FX one={fx_bits(1.0)},root,inv;
    fx_cancel(c);
    c->top=(c->top+7)&7;
    for(U j=0;j<4;j++){
        U bits=MR32(in+j*4);
        FX input=fx_unpack(bits,32);
        if(bits-0x00800000u<0x7f000000u){
            root=root87(c,magnitude87(input));
            inv=quotient87(c,0,(Magnitude87){FX_SIGN,0},magnitude87(root));
        }else if(!(bits<<1)){
            // sqrt preserves negative zero. Its reciprocal has the same sign.
            root=input;
            inv=(FX){FX_INF|(input.bits&FX_SIGN)};
            c->fsw|=FX_ZE;
        }else{
            // Match FLD quieting before the two masked arithmetic operations.
            c->fsw|=input.flags;
            if(input.flags&FX_IE)input.bits|=FX_Q;
            input.flags=0;
            root=arithmetic87(c,input,(FX){0},FX_SQRT);
            inv=arithmetic87(c,one,root,FX_QUOTIENT);
        }
        fx_write(c,0,inv);
        MR32(out+j*4)=fx_real_store(c,32);
    }
    fx_write(c,7,root);
    fx_write(c,6,one);
    c->top=(c->top+1)&7;
    c->eax=out;c->ecx=in;
    leafReturn(t,0x40b1f4);
    return 1;
}

// Keep the polynomial's x87 intermediates in local FX values. Every
// multiply/add still rounds at the guest precision. Only the final
// arithmetic operation's C1 is live. Exception flags remain sticky.
static inline FX coefficient(U address){
    return fx_unpack(MR32(address),32);
}
static inline FX times87(CPU *c,FX a,FX b){
    return arithmetic87(c,a,b,FX_MUL);
}
static inline FX minus87(CPU *c,FX a,FX b){
    return arithmetic87(c,a,b,FX_SUB);
}

int polynomial(Thread *t){
    CPU *c=&t->cpu;
    U sp=c->esp,input=MR32(sp+4);
    if((c->fcw&63)!=63 || !freeStack(t,4) || (t->mxcsr_delta&0xffc0) ||
       (input&0x7fffffffu)>0x49800000u)return 0;
    FX arg=fx_unpack(input,32);
    fx_cancel(c);
    FX shifted=arithmetic87(c,arg,coefficient(0xdd6408),FX_ADD);
    shifted.bits&=~FX_SIGN;
    c->top=(c->top+7)&7;
    fx_write(c,0,shifted);
    U raw=fx_real_store(c,32);
    float f;
    __builtin_memcpy(&f,&raw,4);
    float scaled=f*MRF32(0xdd6578);
    U turns=x86_cvt_i32(__builtin_trunc((double)scaled));
    float reduced=(f-(float)(int)turns*MRF32(0xdd6574))-MRF32(0xdd6558);
    float x=reduced*reduced,xx=x*x;
    MRF32(sp+4)=x;
    MRF32(sp-4)=xx;
    c->eax=turns;
    c->ecx=MR32(sp-4);
    __builtin_memset(c->xmm,0,32);
    c->xmm[0].f[0]=x;c->xmm[1].f[0]=xx;
    FX u=fx_unpack(MR32(sp+4),32),v=fx_unpack(c->ecx,32);
    c->fsw|=u.flags|v.flags;
    FX p=minus87(c,coefficient(0xdd656c),times87(c,coefficient(0xdd6570),u));
    FX q=minus87(c,coefficient(0xdd6564),times87(c,u,coefficient(0xdd6568)));
    FX high=arithmetic87(c,times87(c,p,v),q,FX_ADD);
    high=times87(c,high,times87(c,v,v));
    FX mid=times87(c,v,minus87(c,coefficient(0xdd655c),times87(c,u,coefficient(0xdd6560))));
    FX one={fx_bits(1.0)};
    FX low=minus87(c,one,times87(c,u,coefficient(0xec8638)));
    FX sum=arithmetic87(c,mid,low,FX_ADD);
    fx_cancel(c);
    FX answer=arithmetic87(c,sum,high,FX_ADD);
    // FSAVE can inspect the value bits even in vacated slots.
    fx_write(c,5,one);fx_write(c,6,low);fx_write(c,7,high);
    fx_write(c,0,answer);
    t->x87_busy|=1u<<c->top;
    leafReturn(t,0x40b1b2);
    return 1;
}
