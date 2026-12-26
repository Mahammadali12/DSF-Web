#include "runtime.h"
#include "probe.h"
#ifdef __wasm__
__attribute__((import_module("env"),import_name("fault"))) void report_fault(U,U,U);
#else
#include <stdio.h>
uint8_t *g_mem;
#endif
_Noreturn void fault(U source,U target,U why){
#ifdef __wasm__
    report_fault(source,target,why);
#else
    fprintf(stderr,"trap source=%08x target=%08x reason=%u\n",source,target,why);
#endif
    __builtin_trap();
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
    for(;;){
        U pc=t->cpu.eip,index=(pc-first)>>8;
        if(pc<first || index>=count || !regions[index])fault(t->source,pc,HOLE);
        int action=regions[index](t);
        if(action==NEXT)continue;
        if(action==UNWIND)return UNWIND;
        if(action!=RETURNED || t->cpu.eip!=expected)fault(t->source,t->cpu.eip,WRONG_RETURN);
        return 0;
    }
}
int invoke(Thread*t,U src,U dst,U resume){
    CPU*c=&t->cpu;
    PUSH32(resume);
    tail(t,src,dst);
    return execute(t,resume);
}
int unwind_test(void);
int probe(void){
    Thread t={0};
    U stack[128],sp=(U)(stack+96);
    t.cpu.esp=sp;
    // Jump through a real guest register to a lifted function. Enter its
    // RET separately to check alternate entry and immediate stack cleanup.
    t.cpu.eax=LEAF;
    if(invoke(&t,LEAF,INDIRECT,LEAF) || t.cpu.eax!=RESULT || t.cpu.esp!=sp)
        fault(INDIRECT,t.cpu.eax,TEST_FAILURE);
    if(invoke(&t,LEAF,INTERIOR,LEAF) || t.cpu.esp!=sp+ADJUST)
        fault(INTERIOR,t.cpu.esp,TEST_FAILURE);
    t.cpu.esp=sp;t.cpu.eax=LEAF;
    if(invoke(&t,LEAF,CALLER,LEAF) || t.cpu.eax!=RESULT || t.cpu.esp!=sp)
        fault(CALLER,t.cpu.esp,TEST_FAILURE);
    return 1;
}
void negative(int which){
    U stack[128];Thread t={0};t.cpu.esp=(U)(stack+96);
    t.cpu.eax=which==0?0:which==1?GAP:BAD;
    if(which==3){
        t.cpu.eip=INTERIOR;
        ((U*)t.cpu.esp)[0]=LEAF;
        execute(&t,INDIRECT);
    }else invoke(&t,LEAF,INDIRECT,LEAF);
    fault(LEAF,which,TEST_FAILURE);
}
#ifndef __wasm__
int main(int argc,char**argv){
    if(argc>1)negative(argv[1][0]-'0');
    printf("probe=%d unwind=%d\n",probe(),unwind_test());return 0;
}
#endif
