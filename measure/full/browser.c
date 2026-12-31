// Browser entry points for the Stage 4 translation units. The guest stack
// is authoritative whenever we yield to the scheduler or a Windows import.
#include "runtime.h"
#include "controls.inc"

#define EXPORT(name) __attribute__((export_name(#name)))
__attribute__((import_module("env"),import_name("fault"))) void report_fault(U,U,U);
_Noreturn void fault(U src,U dst,U why){
    report_fault(src,dst,why);
    __builtin_trap();
}

static Thread guest;
static U steps,budget,depth;
EXPORT(reset) void reset(U fs,U sp){
    guest=(Thread){0};
    guest.cpu.fs_base=fs;
    guest.cpu.esp=sp;
    guest.cpu.fcw=0x37f;
    eflags_set(&guest.cpu,514);
}
EXPORT(context) U context(void){return (U)&guest;}
EXPORT(size) U size(void){return sizeof guest;}
EXPORT(reg) U reg(U i){
    if(i<8)return (U)&guest.cpu.r[i];
    if(i==8)return (U)&guest.cpu.fs_base;
    if(i==9)return (U)&guest.cpu.eip;
    return (U)&steps;
}
int tail(Thread*t,U src,U dst){
    t->source=src;t->cpu.eip=dst;return NEXT;
}
int popret(Thread*t,U src,U bytes){
    CPU*c=&t->cpu;
    t->source=src;
    POP32(c->eip);
    c->esp+=bytes;
    return RETURNED;
}
static int execute(Thread*t,U expected){
    while(steps<budget){
        U pc=t->cpu.eip,index=(pc-first)>>8;
        if(index>=count)return UNWIND;
        if(!regions[index])fault(t->source,pc,HOLE);
        steps++;
        int action=regions[index](t);
        if(action==UNWIND)return UNWIND;
        if(action==RETURNED&&depth)return t->cpu.eip==expected?NEXT:UNWIND;
    }
    return UNWIND;
}
int invoke(Thread*t,U src,U dst,U resume){
    CPU*c=&t->cpu;
    PUSH32(resume);
    // Same MDXN streamer constructor hook as runtime/process.mjs.
    if(src==0x8579a3 && dst==0x8fb340)dst=0x48000040;
    tail(t,src,dst);
    if(depth>=128)return UNWIND;
    depth++;
    int result=execute(t,resume);
    depth--;
    return result;
}
EXPORT(run) U run(U pc,U limit){
    guest.cpu.eip=pc;
    steps=depth=0;budget=limit;
    do {
        execute(&guest,0);
    } while(steps<budget && ((guest.cpu.eip-first)>>8)<count);
    return guest.cpu.eip;
}
