#include "runtime.h"

typedef struct {U pc,batch,adjust,fast;void (*hook)(void);unsigned char original[5];} Site;
#include "sites.h"
#define N (sizeof(sites)/sizeof(*sites))
typedef struct {U pc,fast,started,equal;} Counts;
static Counts counts[N];
U leaf_hits[3];
static U low,high,stopped;
extern void report(const void*,U,U);
extern void bounds(U*,U*);
extern U current_frame(void);
extern void stop_game(void);
static void snapshot(U why,U id,U where,U original,U lifted){
    U log[4+N*4+8]={current_frame(),low,high,why};
    U pos=4;
    for(U i=low;i<=high;i++){
        log[pos++]=sites[i].pc;
        log[pos++]=sites[i].fast;
        log[pos++]=__atomic_load_n(&counts[i].started,__ATOMIC_RELAXED);
        log[pos++]=__atomic_load_n(&counts[i].equal,__ATOMIC_RELAXED);
    }
    if(why){
        log[pos++]=id;log[pos++]=sites[id].pc;log[pos++]=where;
        log[pos++]=original;log[pos++]=lifted;
    }
    report(log,pos*4,why);
}
static _Noreturn void mismatch(U id,U why,U where,U a,U b){
    if(!__atomic_exchange_n(&stopped,1,__ATOMIC_SEQ_CST))snapshot(why,id,where,a,b);
    else for(;;)__asm__ volatile("pause");
    stop_game();
    __builtin_trap();
}
void install_diff(void){
    bounds(&low,&high);
    if(low>high || high>=N)stop_game();
    for(U i=low;i<=high;i++){
        const Site*s=sites+i;
        if(memcmp((void*)s->pc,s->original,5))mismatch(i,1,s->pc,0,0);
        MR8(s->pc)=0xe9;
        MR32(s->pc+1)=(U)s->hook-s->pc-5;
    }
}
// Each instrumented function is a leaf (plan.py). Freeze admission at
// Present 2910, then drain every hook from prepare through the final check.
// A mismatch still writes error.bin immediately and never counts as equal.
static U active;
#define CLOSED (1u<<31)
static void enter_check(void){
    for(;;){
        U n=__atomic_load_n(&active,__ATOMIC_RELAXED);
        if(n&CLOSED){__asm__ volatile("pause");continue;}
        if(__atomic_compare_exchange_n(&active,&n,n+1,0,__ATOMIC_ACQUIRE,__ATOMIC_RELAXED))return;
    }
}
void report_diff(void){
    __atomic_fetch_or(&active,CLOSED,__ATOMIC_ACQ_REL);
    while(__atomic_load_n(&active,__ATOMIC_ACQUIRE)!=CLOSED)__asm__ volatile("pause");
    snapshot(0,0,0,0,0);
    __atomic_store_n(&active,0,__ATOMIC_RELEASE);
}
typedef struct {U fx[128],resume,stack[64],dest[4];} Before;
static Before* before(U *entry){return (Before*)(((U)entry+63)&~15u);}
void prepare(U *entry,U id){
    enter_check();
    U sp=(U)entry+3108;
    Before *b=before(entry);
    b->resume=MR32(sp);
    memcpy(b->stack,(void*)(sp-256),256);
    if(sites[id].batch==4)b->dest[0]=MR32(sp+4);
    else if(sites[id].batch>=2)memcpy(b->dest,(void*)MR32(sp+4),16);
}
// PUSHAD order is reversed with the flags word following EAX.
void compare(U *after,U id){
    const Site*s=sites+id;
    U *entry=after-640,sp=(U)after+548;
    Before*b=before(entry);
    U *fx=(U*)(((U)after-512)&~15u);
    U result[4],stack[64],out=0;
    Thread thread={0},*t=&thread;
    CPU*c=&thread.cpu;
    for(U j=0;j<8;j++)c->r[j]=entry[7-j];
    c->esp=sp+4;
    eflags_set(c,entry[8]);
    c->fcw=b->fx[0];c->fsw=b->fx[0]>>16;c->top=c->fsw>>11&7;
    t->mxcsr_delta=b->fx[6]^0x1f80;
    memcpy(c->xmm,b->fx+40,128);
    memcpy(stack,(void*)(sp-256),256);
    memcpy((void*)(sp-256),b->stack,256);
    if(s->batch==4){
        result[0]=MR32(sp+4);
        MR32(sp+4)=b->dest[0];
        t->x87_busy=b->fx[1]&255;
    }else if(s->batch>=2){
        out=MR32(sp+4);
        memcpy(result,(void*)out,16);
        memcpy((void*)out,b->dest,16);
    }
    if(s->batch==3 && (b->fx[1]&255))mismatch(id,2,sp,b->fx[1]&255,0);
    __atomic_fetch_add(&counts[id].started,1,__ATOMIC_RELAXED);
    if(invoke(t,b->resume,s->pc,b->resume))mismatch(id,3,sp,b->resume,c->eip);
    for(U j=0;j<8;j++){
        U v=j==4?sp+4+s->adjust:after[7-j];
        if(v!=c->r[j])mismatch(id,4,j,v,c->r[j]);
        if(j!=4)after[7-j]=c->r[j];
    }
    U flags=eflags_get(c),mask=0xcd5;
    if((flags^after[8])&mask)mismatch(id,5,mask,after[8],flags);
    after[8]=(after[8]&~mask)|(flags&mask);
    if(MR32(sp)!=b->resume)mismatch(id,6,sp,b->resume,MR32(sp));
    for(U j=0;j<64;j++){
        U addr=sp-256+j*4;
        if(stack[j]!=MR32(addr))mismatch(id,7,j,stack[j],MR32(addr));
    }
    if(out)for(U j=0;j<4;j++)if(result[j]!=MR32(out+j*4))
        mismatch(id,8,j,result[j],MR32(out+j*4));
    for(U j=0;j<32;j++){
        U val=c->xmm[j>>2].u32[j&3];
        if(fx[40+j]!=val)mismatch(id,9,j,fx[40+j],val);
        fx[40+j]=val;
    }
    if(fx[0]!=(c->fcw|((U)fsw_get(c)<<16)))mismatch(id,10,0,fx[0],c->fcw|((U)fsw_get(c)<<16));
    if(s->batch==4){
        if(result[0]!=MR32(sp+4))mismatch(id,8,0,result[0],MR32(sp+4));
        if((fx[1]&255)!=t->x87_busy)mismatch(id,11,1,fx[1]&255,t->x87_busy);
        U extended[3]={0};
        fx_extended(c,0,(U)extended,1);
        // FXSAVE stores ST(0) at byte 32 independent of physical TOP.
        for(U j=0;j<3;j++){
            U val=fx[8+j]&(j==2?65535u:~0u);
            if(val!=extended[j])mismatch(id,13,j,val,extended[j]);
        }
    }else if((fx[1]^b->fx[1])&255)mismatch(id,11,1,fx[1]&255,b->fx[1]&255);
    if(fx[6]!=(t->mxcsr_delta^0x1f80))mismatch(id,12,6,fx[6],t->mxcsr_delta^0x1f80);
    __atomic_fetch_add(&counts[id].equal,1,__ATOMIC_RELAXED);
    __atomic_fetch_sub(&active,1,__ATOMIC_RELEASE);
}
