#include <stdint.h>
#include "entries.h"
typedef struct {uint64_t bits;uint16_t sw[5];
#ifdef EXTRA
    uint8_t scratch[144]; // FSAVE writes through offset 139.
#endif
} Trace;
static Trace result;
static uint64_t input[2];
#ifdef HARDWARE
#define DECLARE(name,pc) extern void __attribute__((regparm(2))) name(const uint64_t*,Trace*);
PROBES(DECLARE)
#define ADD(name,pc) name,
static void (__attribute__((regparm(2))) *const functions[])(const uint64_t*,Trace*)={PROBES(ADD)};
static void step(unsigned id){functions[id](input,&result);}
#else
#include "runtime.h"
#ifdef EXTRA
static Thread contexts[2];
static unsigned active;
#define th contexts[active]
void wait_x87(Thread*t,U pc){
    if(t->cpu.fsw&~t->cpu.fcw&63)__builtin_trap();
}
#else
static Thread th;
#endif
#ifndef __wasm__
uint8_t *g_mem;
#endif
_Noreturn void fault(U a,U b,U why){__builtin_trap();}
int popret(Thread*t,U src,U bytes){
    CPU*c=&t->cpu; POP32(c->eip); c->esp+=bytes;return RETURNED;
}
int tail(Thread*t,U src,U dst){t->cpu.eip=dst;return NEXT;}
#define ADD(name,pc) pc,
static const U pcs[]={PROBES(ADD)};
static void step(unsigned id){
    U token=1;
    CPU*c=&th.cpu;
    c->eax=(U)input;c->edx=(U)&result;c->esp=(U)&token;c->eip=pcs[id];
    int rc;
    do{rc=regions[(c->eip-first)>>8](&th);}while(rc==NEXT);
    if(rc!=RETURNED || c->esp!=(U)&token+4 || c->eip!=token)__builtin_trap();
}
#endif
unsigned run(unsigned id,uint64_t a,uint64_t b,unsigned count){
    result=(Trace){0};
    input[0]=a;input[1]=b;
#ifndef HARDWARE
#ifdef EXTRA
    active=id>>16;
    id&=65535;
#endif
    // Explicit state import for the separate call-boundary replay only.
    if(count==0)th.cpu.fsw=(uint16_t)a;
#endif
    for(unsigned j=0;j<count;j++)step(id);
    if(id>STATUS_AFTER && id<=FAST_END)step(STATUS_AFTER);
    return (unsigned)&result;
}
#ifndef __wasm__
#include <stdio.h>
#include <time.h>
static uint64_t ns(void){
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC_RAW,&t);
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
int main(void){
    unsigned id,n;
    unsigned long long a,b;
    while(scanf("%u %llx %llx %u",&id,&a,&b,&n)==4){
        if(n>1){
            uint64_t start=ns();
            run(id,a,b,n);
            printf("%llu\n",(unsigned long long)(ns()-start));
        }else{
            run(id,a,b,n);
            printf("%016llx",(unsigned long long)result.bits);
            for(int i=0;i<5;i++)printf(" %04x",result.sw[i]);
            putchar('\n');
        }
    }
    return 0;
}
#endif
