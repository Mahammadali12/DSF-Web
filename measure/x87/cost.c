// Benchmark the eager implementation one layer at a time. The four
// arithmetic units are compiled independently, with no LTO.
#include "runtime.h"
typedef void (*Op)(CPU*,FXBits);
#define UNIT(n) void root##n(CPU*,FXBits),div##n(CPU*,FXBits),rev##n(CPU*,FXBits);
UNIT(0) UNIT(1) UNIT(2) UNIT(3)
static Op const ops[]={root0,root1,root2,root3,div0,div1,div2,div3,rev0,rev1,rev2,rev3};
_Noreturn void fault(U a,U b,U r){__builtin_trap();}
static const double inputs[][2]={
    {2,3},{3,2},{4,2},{5,7},{8,3},{7,11},{-1,0},{0,0},
    {1,0},{0,1},{0x1p-1074,2},{5,0x1p-1074},{10,7},{1,3},{17,9},{13,3}
};
U measure(U variant,U n){
    Thread t={0};
    CPU*c=&t.cpu;
    c->fcw=0x27f;
    Op op=ops[variant];
    U hash=0,flags=0;
    for(U i=0;i<n;i++){
        c->fsw=0;
        c->st[0]=inputs[i&15][0];
        t.x87_exp[0]=0;
        op(c,fx_bits(inputs[i&15][1]));
        // Make every returned status and result observable.
        flags|=c->fsw;
        FXBits v=fx_bits(c->st[0]);
        hash=(hash<<7)|(hash>>25);
        hash+=((U)v^(U)(v>>32))+c->fsw+t.x87_exp[0];
    }
    return (hash<<12)|flags;
}
#ifndef __wasm__
#include <stdio.h>
#include <time.h>
static uint64_t ns(void){
    struct timespec t;clock_gettime(CLOCK_MONOTONIC_RAW,&t);
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
int main(void){
    for(int round=-1;round<7;round++)for(int j=0;j<12;j++){
        U id=(j+5*(round+1))%12;
        uint64_t start=ns();
        U sum=measure(id,round<0?20000:524288);
        uint64_t end=ns();
        if(round>=0)printf("%u %u %llu\n",id,sum,(unsigned long long)(end-start));
    }
}
#endif
