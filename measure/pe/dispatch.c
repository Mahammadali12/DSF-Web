#include "trace.h"
#ifndef __wasm__
#include <stdio.h>
uint8_t *g_mem;
#endif
_Noreturn void fault(U src,U dst,U why){
#ifndef __wasm__
    fprintf(stderr,"trap %08x -> %08x reason %u\n",src,dst,why);
#endif
    __builtin_trap();
}
int tail(Thread*t,U src,U dst){
    if(dst-PE_CODE>=PE_LENGTH)fault(src,dst,HOLE);
    if(src==INDIRECT_SITE && dst!=SHADER_A && dst!=SHADER_B)fault(src,dst,TEST_FAILURE);
    if(src==JUMP_SITE){
        static const U sites[]={REQUIRED_PCS};
        U i=8;
        while(i<sizeof sites/sizeof *sites && sites[i]!=dst)i++;
        if(i==sizeof sites/sizeof *sites)fault(src,dst,TEST_FAILURE);
    }
    t->source=src;
    t->cpu.eip=dst;
    TRACE_ENTRY(t,dst);
    return NEXT;
}
int popret(Thread*t,U src,U bytes){
    CPU*c=&t->cpu;
    t->source=src;
    POP32(c->eip);c->esp+=bytes;
    return RETURNED;
}
int invoke(Thread*t,U src,U dst,U resume){
    CPU*c=&t->cpu;
    PUSH32(resume);
    tail(t,src,dst);
    for(;;){
        U index=(c->eip-first)>>8;
        if(index>=count || !regions[index])fault(t->source,c->eip,HOLE);
        int action=regions[index](t);
        if(action==NEXT)continue;
        if(action!=RETURNED || c->eip!=resume)fault(t->source,c->eip,WRONG_RETURN);
        return 0;
    }
}
U run(U lane,U cw,U steps,U seed){
    Guest g={0};
    Thread*t=&g.t;
    CPU*c=&t->cpu;
    U stack[2048] __attribute__((aligned(16)));
    U sp=(U)(stack+2048);
    c->esp=sp;
    PUSH32(seed);PUSH32(steps);PUSH32(cw);PUSH32(lane);
    invoke(t,0,PE_ENTRY,0);
    if(c->esp!=sp-16 || c->fcw!=cw || c->top || t->x87_busy)fault(PE_ENTRY,c->esp,TEST_FAILURE);
    static const U required[]={REQUIRED_PCS};
    for(U i=0;i<sizeof required/sizeof *required;i++)
        if(!g.seen[required[i]-PE_CODE])fault(PE_ENTRY,required[i],TEST_FAILURE);
    return c->eax;
}
