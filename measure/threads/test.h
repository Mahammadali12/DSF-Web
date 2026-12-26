#pragma once
#include <emscripten.h>
#include <emscripten/threading.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdatomic.h>
#include "entries.h"
#include "inputs.h"
typedef unsigned U;
typedef struct { _Alignas(64) _Atomic int value; } Event;
typedef struct { CPU c; U stack[128]; float a[16],b[16],out[16]; } Context;
extern double epoch;
extern char *cursor;
#define LOG(...) (cursor+=sprintf(cursor,__VA_ARGS__))
#define CHECK(x) do{if(!(x)){fprintf(stderr,"failure %s %d %s\n",__FILE__,__LINE__,#x);abort();}}while(0)
static inline double now(void){return emscripten_get_now()-epoch;}
static inline int post(Event *e,int n){
    atomic_store_explicit(&e->value,n,memory_order_release);
    return __builtin_wasm_memory_atomic_notify((int*)&e->value,1);
}
// Single publisher, single consumer. The sequence itself is the event, so
// notify-before-wait is safe and wraparound is outside this test.
static inline int await(Event *e,int n){
    int blocked=0;
    for(;;){
        int old=atomic_load_explicit(&e->value,memory_order_acquire);
        if(old>=n)return blocked;
        int rc=__builtin_wasm_memory_atomic_wait32((int*)&e->value,old,5000000000LL);
        CHECK(rc!=2);
        blocked|=rc==0;
    }
}
static inline void setup(Context *t,U seed){
    for(U i=0;i<16;i++){
        t->a[i]=1+((i+seed)%11);
        t->b[i]=1+((i*3+seed)%7);
    }
}
static inline void args(Context *t){
    U *s=t->stack+100;
    t->c.esp=(U)s;t->c.ecx=(U)t->a;
    s[0]=PC_matrix;s[1]=(U)t->out;s[2]=(U)t->b;
}
static inline void verify(Context *t){
    CHECK(t->c.eip==PC_matrix && t->c.esp==(U)(t->stack+103) && t->c.eax==(U)t->out);
    for(int i=0;i<16;i++){
        float v=0;
        for(int j=0;j<4;j++)v+=t->a[4*j+i%4]*t->b[4*(i/4)+j];
        CHECK(t->out[i]==v);
    }
}
void indirect(CPU*);
void nested(CPU*);
void stress(void);
void frames(void);
