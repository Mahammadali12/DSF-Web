// Compare the exact fallback and hybrid kernels in separate Wasm modules.
// Use full-width significands, including carry boundaries and exact results.
#define X87_IMPLEMENTATION
#include "runtime.h"
_Noreturn void fault(U src,U pc,U why){__builtin_trap();}

typedef struct { FXBits bits; int extra; U status; } Record;
static Record results[65536];
static inline FXBits next(FXBits *s){
    *s^=*s<<13; *s^=*s>>7; *s^=*s<<17;
    return *s|FX_SIGN;
}
U exercise(U div,U cw,U seed){
    Thread t={0};
    CPU*c=&t.cpu;
    c->fcw=cw;
    FXBits s=seed;
    for(U i=0;i<65536;i++){
        Magnitude87 a={next(&s),(int)(i%127)-63},b={next(&s),(int)(i%101)-50};
        switch(i&15){
        case 0:a.m=FX_SIGN;break;
        case 1:a.m=UINT64_MAX;break;
        case 2:b.m=a.m;break;
        case 3:b.m=FX_SIGN;break;
        case 4:b.m=UINT64_MAX;break;
        case 5:a.m=b.m-1; if(a.m<FX_SIGN)a.m=FX_SIGN;break;
        case 6:a.e=-16382;break;
        case 7:a.e=16383;break;
        }
        c->fsw=0;
        FX x=div?quotient87(c,i&16?FX_SIGN:0,a,b):root87(c,a);
        results[i]=(Record){x.bits,x.extra,c->fsw};
    }
    return (U)results;
}
