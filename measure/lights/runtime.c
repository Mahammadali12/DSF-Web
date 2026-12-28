#include "runtime.h"
#include "bench.h"
#ifdef STATIC_RAYLIB
#include "platform.h"
#include <GLES2/gl2.h>
#ifdef __wasm__
#include <emscripten.h>
extern double host_ms;
#define BEGIN_GL double before=emscripten_get_now()
#define END_GL (host_ms+=emscripten_get_now()-before)
#else
#define BEGIN_GL
#define END_GL
#endif
static void *nullable(U a);
#else
#include "raylib.h"
#include "rlgl.h"
#if defined(__wasm__) && (!defined(REPLAY) || defined(REPAIRED))
#include "desktop.h"
#endif
#ifdef REPLAY
#include "replay.h"
#include "aliases.inc"
#endif
_Static_assert(sizeof(void*)==4 && sizeof(Image)==20 && sizeof(RenderTexture2D)==44,"x86 ABI");
#endif
#ifdef __wasm__
#include <stdio.h>
extern void finish(U);
static void stats(U calls,U fast,U count){
    printf("PATHS %u %u %u\n",calls,fast,count);
}
#else
__declspec(dllimport) __declspec(noreturn) void __stdcall ExitProcess(U);
__declspec(dllimport) void __stdcall WriteFile(U,const void*,U,U*,void*);
__declspec(dllimport) U __stdcall GetStdHandle(U);
static void stats(U calls,U fast,U count){
    char text[]="PATHS 00000000 00000000 00000000\n";
    U a[]={calls,fast,count},n;
    for(U j=0;j<3;j++)for(U k=0;k<8;k++)
        text[6+9*j+k]="0123456789abcdef"[(a[j]>>(28-4*k))&15];
    WriteFile(GetStdHandle(-11),text,sizeof text-1,&n,0);
}
static void finish(U status){ExitProcess(status);}
static unsigned char memory[32<<20];
unsigned char *g_mem=memory;
#endif
_Noreturn void fault(U src,U dst,U why){
#ifdef __wasm__
    printf("TRAP %08x %08x %u\n",src,dst,why);
#else
    stats(src,dst,why);
    ExitProcess(79);
#endif
    __builtin_trap();
}
static void*ptr(U a){
    if(a>=32u<<20)fault(0,a,HOLE);
    return (void*)((uintptr_t)g_mem+a);
}
#ifdef STATIC_RAYLIB
static void *nullable(U a){return a?ptr(a):0;}
#endif
#include "image.inc"
static Thread thread;
static U callback,guestCalls,imports;
U relaxed;
#ifdef PE_COUNT
// Per-PC diagnostic counters. Guest and host transitions are distinct.
// Bound calls bypass invoke, exactly as they do in the release build.
static U ops[65536][2],targets[65536],sources[65536];
static U index_of(U pc){
    if(pc-first>=65535)fault(0,pc,TEST_FAILURE);
    return pc-first;
}
void pe_x87(U pc,U fast){ops[index_of(pc)][fast]++;}
static void counts(void){
    for(U i=0;i<65536;i++){
        if(ops[i][0]|ops[i][1])printf("X87 %x %u %u\n",first+i,ops[i][0],ops[i][1]);
        if(targets[i])printf("TO %x %u\n",first+i,targets[i]);
        if(sources[i])printf("FROM %x %u\n",i==65535?0:first+i,sources[i]);
    }
}
#endif
#ifdef TRACE_EDGES
static struct { U src,dst,count; } edges[1024];
static void dump_edges(void){
    for(U i=0;i<1024;i++)if(edges[i].count)
        stats(edges[i].src,edges[i].dst,edges[i].count);
}
static void edge(U src,U dst){
    U k=((src>>2)^dst)%1024;
    for(U i=0;i<1024;i++,k=(k+1)%1024){
        if(!edges[k].count || (edges[k].src==src && edges[k].dst==dst)){
            edges[k].src=src;edges[k].dst=dst;edges[k].count++;
            return;
        }
    }
    fault(src,dst,TEST_FAILURE);
}
#endif
static void report(void){
#ifdef TRACE_EDGES
    dump_edges();
#endif
#ifdef PE_COUNT
    counts();
#endif
    stats(guestCalls,relaxed,imports);
}
static void frame(U f){
    Thread*t=&thread;
    CPU*c=&t->cpu;
    U sp=c->esp;
    PUSH32(f);
    if(invoke(t,0,callback,0)!=0 || c->esp!=sp-4 || t->x87_busy || c->top)
        fault(t->source,c->eip,TEST_FAILURE);
    c->esp=sp;
}
#ifdef PE_SAMPLE
// Capture the complete guest and the per-thread CPU just before warmup.
// Replay same callbacks in a V8 process with executable PC sampling.
#define PRE_LOOP snapshot
static void snapshot(void){
    EM_ASM({
        Module.parts.push(HEAPU8.slice(0,33554432));
        Module.parts.push(HEAPU8.slice($0,$0+$1));
        Module.parts.push(new Uint32Array([$2,$3,$4,$5]));
    },&thread,sizeof(thread),callback,guestCalls,relaxed,imports);
}
EMSCRIPTEN_KEEPALIVE void replay(U f){frame(f);}
EMSCRIPTEN_KEEPALIVE U state(void){return (U)&thread;}
EMSCRIPTEN_KEEPALIVE void resume_guest(U addr){callback=addr;}
EMSCRIPTEN_KEEPALIVE U calls(U k){return k==0?guestCalls:k==1?relaxed:imports;}
#else
#define PRE_LOOP() ((void)0)
#endif
int popret(Thread*t,U src,U bytes){
    CPU*c=&t->cpu;
    t->source=src;
    POP32(c->eip);
    c->esp+=bytes;
    return RETURNED;
}
#define ARG(T,n) (*(T*)ptr(sp+(n)))
static int host(Thread*t,U src,U dest){
    CPU*c=&t->cpu;
    U sp=c->esp;
    imports++;

    switch(dest){
#include "iat.inc"
    default:fault(src,dest,HOLE);
    }
    return popret(t,dest,0);
}
int tail(Thread*t,U src,U dst){
    if(dst-first>=count*256u)return host(t,src,dst);
    t->source=src;
    t->cpu.eip=dst;
    return NEXT;
}
int invoke(Thread*t,U src,U dst,U resume){
#ifdef TRACE_EDGES
    edge(src,dst);
#endif
    CPU*c=&t->cpu;
    PUSH32(resume);
    int rc=tail(t,src,dst);
    if(rc==NEXT){
        guestCalls++;
#ifdef PE_COUNT
        targets[index_of(dst)]++;
        sources[src?index_of(src):65535]++;
#endif
    }
    while(rc==NEXT){
        U index=(c->eip-first)>>8;
        if(index>=count || !regions[index])fault(t->source,c->eip,HOLE);
        rc=regions[index](t);
    }
    if(rc==UNWIND)return UNWIND;
    if(rc!=RETURNED || c->eip!=resume)fault(t->source,c->eip,WRONG_RETURN);
    return 0;
}
#ifdef __wasm__
int main(void)
#else
void entry(void)
#endif
{
    _Static_assert(LIMIT<(30u<<20),"guest data collides with stack");
    load();
    thread.cpu.esp=32u<<20;
    int rc=invoke(&thread,0,START,0);
#ifdef __wasm__
    if(rc==UNWIND)return 0; // ExitProcess was handled by the browser host
#endif
    fault(0,START,WRONG_RETURN);
}
#ifndef __wasm__
#undef memcpy
void *memcpy(void*dst,const void*src,U len){
    for(U i=0;i<len;i++)((unsigned char*)dst)[i]=((const unsigned char*)src)[i];
    return dst;
}
#endif
