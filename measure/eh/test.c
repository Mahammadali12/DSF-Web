#include "bind.h"
#include "binding.h"
#ifdef __wasm__
__attribute__((import_module("env"),import_name("trace"))) void trace(U,U,U,U);
#else
#include <stdio.h>
#include <sys/mman.h>
static void trace(U event,U pc,U sp,U frame){
    fprintf(stderr,"%02u %08x esp=%08x fs0=%08x\n",event,pc,sp,frame);
}
#endif
#define CHECK(ok) do{if(!(ok))fault(__LINE__,c->eip,TEST_FAILURE);}while(0)
typedef struct {
    Exceptions eh;
    U buf,mode,injected,cleaned,personality,filter,landed,destroyed,exception,inner_frame;
} Test;
static int observe(Thread*t){
    CPU*c=&t->cpu;
    Test*x=(Test*)t->chain;
    U pc=c->eip,head=MR32(c->fs_base);
    if(x->mode==5 && pc==EH_save)x->buf=MR32(c->esp+4);
    if(x->mode==5 && pc==EH_resume){
        CHECK(c->eax==1 && c->esp==MR32(x->buf+16)+4);
        x->landed++;
    }
    if(pc==EH_inject4 && x->mode==4 && !x->injected){
        x->injected++;
        trace(4,pc,c->esp,head);
        CHECK(MR32(head+4)==EH_h4 && !MR32(head+12));
        PUSH32(0);PUSH32(0);PUSH32(0);PUSH32(0xc0000005);
        if(invoke(t,pc,EH_RaiseException,pc))return UNWIND;
        fault(pc,0,TEST_FAILURE);
    }
    if(pc==EH_inject && x->mode==3){
        x->injected++;
        trace(3,pc,c->esp,head);
        CHECK(MR32(head+4)==EH_h3 && !MR32(head+12));
        if(invoke(t,pc,EH_inner,pc))return UNWIND;
        fault(pc,0,TEST_FAILURE);
    }
    if(pc==EH_callback){
        trace(5,pc,c->esp,head);
        CHECK(MR32(head+4)==EH_thunk && !MR32(head+8) && MR32(EH_flag)==1);
        x->inner_frame=head;
        if(x->mode==5){
            CHECK(x->buf && MR32(x->buf+24)==~0u);
            x->injected++;
            PUSH32(0);PUSH32(x->buf);
            if(invoke(t,pc,EH_restore,pc))return UNWIND;
            fault(pc,0,TEST_FAILURE);
        }
        PUSH32(EH_desc);PUSH32(x->exception);
        if(invoke(t,pc,EH_throw,pc))return UNWIND;
        fault(pc,0,TEST_FAILURE);
    }
    if(pc==EH_personality)x->personality++;
    if(pc==EH_filter3 || pc==EH_filter4)x->filter++;
    if(pc==EH_destructor)x->destroyed++;
    if(pc==EH_action){
        CHECK(x->eh.phase && MR32(x->inner_frame+8)==~0u);
        x->cleaned++;
    }
    if(pc==EH_land3 || pc==EH_land4)x->landed++;
    if(pc==EH_save || pc==EH_restore || pc==EH_resume || pc==EH_personality || pc==EH_thunk || pc==EH_h3 || pc==EH_h4 ||
       pc==EH_RaiseException || pc==EH_RtlUnwind || pc==EH_filter3 || pc==EH_filter4 ||
       pc==EH_land3 || pc==EH_land4 || pc==EH_throw || pc==EH_action || pc==EH_destructor)
        trace(10+x->eh.phase,pc,c->esp,head);
    return NOT_BOUND;
}
static U arena[2][32768];
static void run(U mode,U *storage){
    Thread th={0},*t=&th;
    CPU*c=&t->cpu;
    Test x={0};
    U teb=(U)storage,top=teb+sizeof(arena[0]),sp=top-64;
    c->fs_base=teb;
    MR32(teb)=~0u;MR32(teb+4)=top;MR32(teb+8)=teb+4096;MR32(teb+24)=teb;
    bind_exceptions(t,&x.eh,teb+256);
    x.eh.fixture=observe;
    x.mode=mode;
    x.exception=teb+3072;
    MR32(x.exception)=0;
    c->esp=sp;c->ebp=sp+16;c->ebx=13;c->edi=23;c->esi=33;
    U arg=teb+3200;
    MR32(arg+40)=6;
    MR32(EH_flag)=0;
    if(mode==5){PUSH32(0);PUSH32(EH_inner);}
    PUSH32(arg);
    U entry=mode==3?EH_outer:mode==4?EH_four:EH_caller;
    CHECK(!invoke(t,0,entry,0));
    if(mode==4)c->esp+=4; // cdecl, vs RET 4 for the CPUID wrapper
    if(mode==5)c->esp+=12;
    trace(20,c->eip,c->esp,MR32(teb));
    CHECK(c->esp==sp && c->ebp==sp+16 && MR32(teb)==~0u);
    CHECK(c->ebx==13 && c->edi==23 && c->esi==33 && !(c->eax&255));
    CHECK(!x.eh.active && !x.eh.selected && !x.eh.root.landing && !x.eh.phase);
    CHECK(x.injected==1 && x.filter==(mode!=5) && x.landed==2);
    CHECK(!MR32(x.eh.ptd+0x90));
    if(mode==3){
        CHECK(x.personality==2 && x.cleaned==1 && !MR32(EH_flag));
        CHECK(x.destroyed==1 && MR32(x.exception)==EH_vptr);
        CHECK(MR32(x.eh.record)==0xe06d7363 && MR32(x.eh.record+28)==EH_desc);
    }else if(mode==5){
        CHECK(!x.eh.jump && !x.eh.root.current && !MR32(arg+92));
        CHECK(x.personality==1 && x.cleaned==1 && !MR32(EH_flag));
    }else CHECK(!x.cleaned && !x.destroyed && MR32(x.eh.record)==0xc0000005);
    trace(21,mode,sp,MR32(teb));
}
U image_base(void){return EH_base;}
U verify(void){
    bind_imports();
    run(4,arena[0]);
    run(3,arena[1]);
    run(5,arena[0]);
    return 1;
}
#ifndef __wasm__
int __wrap_main(void){
    void *p=mmap((void*)EH_base,EH_size,PROT_READ|PROT_WRITE,MAP_ANONYMOUS|MAP_PRIVATE|MAP_FIXED_NOREPLACE,-1,0);
    FILE *f=fopen(".bench/eh/image","rb");
    if(p!=(void*)EH_base || !f || fread(p,EH_size,1,f)!=1)return 2;
    fclose(f);
    return verify()!=1;
}
#endif
