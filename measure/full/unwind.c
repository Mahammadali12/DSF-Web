#include "runtime.h"
// Scope records are owned by one Thread and are live only during their
// activation. No platform longjmp crosses a Wasm or C activation.
enum { SEH=1, CPP, JUMP };
struct Scope {
    Scope *outer;
    CPU saved;
    U kind, token, cleanup;
};
static void enter(Thread *t,Scope *s,U kind,U token,U cleanup){
    s->outer=t->chain;s->saved=t->cpu;s->kind=kind;s->token=token;
    s->cleanup=cleanup;t->chain=s;
}
static int raise_guest(Thread *t,U kind,U token,U value){
    for(Scope *s=t->chain;s;s=s->outer){
        if(s->kind!=kind || s->token!=token)continue;
        t->destination=s;t->reason=kind;t->value=(kind==JUMP && !value)?1:value;
        return UNWIND;
    }
    fault(t->cpu.eip,token,BAD_UNWIND);
}
static int leave(Thread *t,Scope *s,int result){
    if(t->chain!=s)fault(t->cpu.eip,s->saved.eip,BAD_UNWIND);
    t->chain=s->outer;
    if(s->cleanup)t->cleaned=t->cleaned*10+s->cleanup;
    if(result!=UNWIND || t->destination!=s)return result;
    t->cpu=s->saved;
    t->cpu.eax=t->value;
    t->destination=0;t->reason=0;
    return RETURNED;
}
// Separate non-inline host frames exercise propagation with a mismatched
// handler between the throw and catch. The cleanup log is ordered.
#define FRAME __attribute__((noinline))
static FRAME int third(Thread*t,U k,U token){
    Scope s;enter(t,&s,0,0,3);
    t->cpu.esp-=32;t->cpu.ebp=0;t->cpu.eip=3;t->cpu.ebx=0;
    return leave(t,&s,raise_guest(t,k,token,k==JUMP?0:42));
}
static FRAME int second(Thread*t,U k,U token){
    Scope s;enter(t,&s,k,token+1,2);
    t->cpu.esp-=20;t->cpu.eip=2;
    int rc=third(t,k,token);
    if(rc!=UNWIND)fault(2,token,BAD_UNWIND);
    return leave(t,&s,rc);
}
static FRAME int first_call(Thread*t,U k,U token){
    Scope s;enter(t,&s,0,0,1);
    t->cpu.esp-=16;t->cpu.eip=1;
    int rc=second(t,k,token);
    if(rc!=UNWIND)fault(1,token,BAD_UNWIND);
    return leave(t,&s,rc);
}
FRAME int unwind_test(void){
    Thread t={0};
    U stack[128];
    for(U k=SEH;k<=JUMP;k++){
        U token=k+10;
        t.cpu.esp=(U)(stack+120);t.cpu.ebp=(U)(stack+126);
        t.cpu.ebx=token;t.cpu.eip=token;t.cleaned=0;
        Scope landing;
        enter(&t,&landing,k,token,0);
        int rc=first_call(&t,k,token);
        if(rc!=UNWIND || leave(&t,&landing,rc)!=RETURNED || t.chain || t.destination ||
           t.reason || t.cleaned!=321 || t.cpu.esp!=(U)(stack+120) || t.cpu.ebp!=(U)(stack+126)
           || t.cpu.ebx!=token || t.cpu.eip!=token || t.cpu.eax!=(k==JUMP?1:42))
            fault(k,t.cleaned,TEST_FAILURE);
    }
    return t.cleaned;
}
