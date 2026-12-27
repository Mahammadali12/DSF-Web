// Optimized-code PC samples, confined to this worker's integration intervals.
#define _GNU_SOURCE
#include <assert.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>
#include <ucontext.h>
static volatile sig_atomic_t active,n;
static volatile uintptr_t pcs[200000];
static timer_t id;
static void tick(int sig,siginfo_t *si,void *ctx){
    if(active && n<200000){
#ifdef __i386__
        pcs[n++]=((ucontext_t*)ctx)->uc_mcontext.gregs[REG_EIP];
#else
        pcs[n++]=((ucontext_t*)ctx)->uc_mcontext.gregs[REG_RIP];
#endif
    }
}
static void start(void){
    int sig=SIGRTMIN+7;
    struct sigaction a={.sa_sigaction=tick,.sa_flags=SA_SIGINFO|SA_RESTART};
    assert(!sigaction(sig,&a,NULL));
    struct sigevent e={.sigev_notify=SIGEV_THREAD_ID,.sigev_signo=sig};
    e._sigev_un._tid=gettid();
    assert(!timer_create(CLOCK_MONOTONIC,&e,&id));
    struct itimerspec t={{0,73391},{0,73391}};
    assert(!timer_settime(id,0,&t,NULL));
}
static void stop(void){
    active=0;
    assert(!timer_delete(id));
    assert(n>0 && n<200000);
    for(int i=0;i<n;i++)printf("pc %lx\n",(unsigned long)pcs[i]);
}
#ifdef __i386__
void mark(unsigned on){active=on;}
#else
#include <node_api.h>
static napi_value control(napi_env env,napi_callback_info info){
    napi_value v;
    size_t argc=1;
    int x;
    assert(!napi_get_cb_info(env,info,&argc,&v,NULL,NULL));
    assert(!napi_get_value_int32(env,v,&x));
    if(x==2)start();
    else if(x==3)stop();
    else active=x;
    return v;
}
NAPI_MODULE_INIT(){
    napi_value v;
    assert(!napi_create_function(env,"control",7,control,NULL,&v));
    return v;
}
#endif
