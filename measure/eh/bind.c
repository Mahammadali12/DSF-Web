#include "bind.h"
#include "binding.h"

#define REQUIRE(ok,detail) do{if(!(ok))fault(t->cpu.eip,(detail),BAD_UNWIND);}while(0)
static void check_frame(Thread*t,U frame){
    U teb=t->cpu.fs_base;
    REQUIRE(!(frame&3) && frame>=MR32(teb+8) && frame<=MR32(teb+4)-16,frame);
    U next=MR32(frame);
    REQUIRE(next>frame,next);
    U h=MR32(frame+4);
    for(U j=0;j<sizeof(handlers)/sizeof(*handlers);j++)if(handlers[j]==h)return;
    fault(frame,h,BAD_UNWIND);
}
// x86 EXCEPTION_DISPOSITION handlers are cdecl. Search and termination
// both execute Driver's own code, including cookie checks and funclets.
static int handler(Thread*t,U frame,U *result){
    Exceptions*e=(Exceptions*)t->chain;
    CPU*c=&t->cpu,saved=*c;
    check_frame(t,frame);
    U h=MR32(frame+4);
    PUSH32(0);
    PUSH32(e->context);
    PUSH32(frame);
    PUSH32(e->record);
    if(invoke(t,saved.eip,h,saved.eip))return UNWIND;
    REQUIRE(c->esp==saved.esp-16,c->esp);
    *result=c->eax;
    *c=saved;
    return RETURNED;
}
static int search(Thread*t){
    Exceptions*e=(Exceptions*)t->chain;
    CPU*c=&t->cpu;
    U sp=c->esp,n=MR32(sp+12),args=MR32(sp+16);
    REQUIRE(!e->active && n<=15,n);
    e->active=1;
    U rec=e->record;
    MR32(rec)=MR32(sp+4);
    MR32(rec+4)=MR32(sp+8)&1;
    MR32(rec+8)=0;
    MR32(rec+12)=MR32(sp);
    MR32(rec+16)=n;
    for(U j=0;j<n;j++)MR32(rec+20+4*j)=MR32(args+4*j);
    // i386 CONTEXT_CONTROL | CONTEXT_INTEGER.
    U ctx=e->context;
    MR32(ctx)=0x10003;
    MR32(ctx+156)=c->edi;MR32(ctx+160)=c->esi;MR32(ctx+164)=c->ebx;
    MR32(ctx+168)=c->edx;MR32(ctx+172)=c->ecx;MR32(ctx+176)=c->eax;
    MR32(ctx+180)=c->ebp;MR32(ctx+184)=MR32(sp);MR32(ctx+192)=eflags_get(c);
    MR32(ctx+196)=sp+20;
    for(U f=MR32(c->fs_base);f!=~0u;f=MR32(f)){
        U disposition;
        if(handler(t,f,&disposition)==UNWIND)return UNWIND;
        if(disposition==0){
            REQUIRE(!(MR32(rec+4)&1),rec);
            REQUIRE(MR32(ctx+184)==MR32(sp) && MR32(ctx+196)==sp+20,ctx);
            e->active=0;
            return popret(t,c->eip,16);
        }
        REQUIRE(disposition==1,disposition);
    }
    fault(c->eip,MR32(rec),BAD_UNWIND);
}
static int unwind(Thread*t){
    CPU*c=&t->cpu;
    Exceptions*e=(Exceptions*)t->chain;
    U target=MR32(c->esp+4),ip=MR32(c->esp+8),rec=MR32(c->esp+12);
    U saved=e->record;
    if(e->jump){
        REQUIRE(!e->active && rec && MR32(rec)==0x80000026u,rec);
        e->record=rec;
    }else REQUIRE(e->active && (!rec || rec==e->record),rec);
    REQUIRE(!e->phase,rec);
    REQUIRE(ip==MR32(c->esp),ip);
    if(!e->jump || target!=~0u)check_frame(t,target);
    e->phase=1;
    U flags=MR32(e->record+4);
    MR32(e->record+4)=flags|2;
    U teb=c->fs_base;
    while(MR32(teb)!=target){
        U f=MR32(teb),disp;
        REQUIRE(f<target,f);
        if(handler(t,f,&disp)==UNWIND)fault(c->eip,f,BAD_UNWIND);
        REQUIRE(disp==1 && MR32(teb)==f,f);
        MR32(teb)=MR32(f);
    }
    MR32(e->record+4)=flags;
    e->phase=0;
    e->record=saved;
    if(!e->jump){
        e->selected=target;
        e->selected_level=MR32(target+12);
    }
    c->eax=MR32(c->esp+16);
    return popret(t,c->eip,16);
}
static int dispatch(Thread*t){
    CPU*c=&t->cpu;
    Exceptions*e=(Exceptions*)t->chain;
    U pc=c->eip;
    if(e->fixture){
        int action=e->fixture(t);
        if(action!=NOT_BOUND)return action;
    }
    if(pc==EH_save){
        Activation *a=e->root.current->parent;
        REQUIRE(a && MR32(c->esp)==EH_resume,pc);
        a->environment=MR32(c->esp+4);
        a->continuation=MR32(c->esp);
    }
    if(pc==EH_restore){
        U buf=MR32(c->esp+4);
        Activation *a=e->root.current->parent;
        while(a && a->environment!=buf)a=a->parent;
        REQUIRE(a && buf && !e->jump && !e->active,buf);
        REQUIRE(MR32(buf+20)==a->continuation && MR32(buf+16)<a->slot &&
                MR32(buf+16)>c->esp,buf);
        e->jump=buf;
    }
    if(e->jump && t->source==EH_transfer){
        U buf=e->jump;
        REQUIRE(pc==MR32(buf+20) && c->esp==MR32(buf+16)+4 &&
                MR32(c->fs_base)==MR32(buf+24),buf);
        e->root.landing=c->esp-4;
        e->jump=0;
        return UNWIND;
    }
    if(pc==EH_RaiseException)return search(t);
    if(pc==EH_RtlUnwind)return unwind(t);
    if(pc==EH_ptd){
        c->eax=e->ptd;
        return popret(t,pc,0);
    }
    if(pc==EH_VirtualQuery){
        U addr=MR32(c->esp+4),out=MR32(c->esp+8);
        REQUIRE(MR32(c->esp+12)>=28 && addr-EH_base<EH_size,addr);
        // Report the section containing the PE address to the CRT.
        U nt=EH_base+MR32(EH_base+60);
        U s=nt+24+MR16(nt+20);
        for(U j=0;j<MR16(nt+6);j++,s+=40){
            U start=EH_base+MR32(s+12),size=(MR32(s+8)+4095)&~4095u;
            if(addr-start>=size)continue;
            U bits=MR32(s+36);
            MR32(out)=start;MR32(out+4)=EH_base;MR32(out+8)=0x80;
            MR32(out+12)=size;MR32(out+16)=0x1000;
            MR32(out+20)=(bits&0x20000000)?0x20:(bits&0x80000000)?4:2;
            MR32(out+24)=0x1000000;
            c->eax=28;
            return popret(t,pc,12);
        }
        fault(pc,addr,BAD_UNWIND);
    }
    U f=e->selected;
    if(f && c->ebp==f+16 && MR32(c->fs_base)==f){
        U h=MR32(f+4);
        if(h==EH_h3 || h==EH_h4){
            // The CRT has validated and selected the scope, updated its
            // state and transferred control to the handler with EBP set.
            // Landing pads restore ESP from their actual guest frame.
            U table=MR32(f+8);
            if(h==EH_h4)table=(table^MR32(EH_cookie))+16;
            U level=e->selected_level;
            if(level<65536 && MR32(table+12*level+8)==pc){
                REQUIRE(MR32(table+12*level)==MR32(f+12),f);
                e->root.landing=f;
                e->selected=e->active=0;
                return UNWIND;
            }
        }
    }
    return NOT_BOUND;
}
void bind_imports(void){
    MR32(EH_RaiseException)=EH_RaiseException;
    MR32(EH_RtlUnwind)=EH_RtlUnwind;
    MR32(EH_VirtualQuery)=EH_VirtualQuery;
}
void bind_exceptions(Thread*t,Exceptions*e,U space){
    *e=(Exceptions){0};
    e->root.dispatch=dispatch;
    e->ptd=space;
    e->record=space+0x300;
    e->context=space+0x400;
    t->chain=&e->root;
}
