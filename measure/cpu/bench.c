// Shared i386 / Wasm test loop. The original calls point into the unmodified
// PE text section linked at its original VA. No emulation in that baseline.
#include "entries.h"
typedef uint32_t U;
typedef struct {
    float a[16], b[16];
    U mask[4], output[16], ret, pair[2], node[3][4], batch[4], keys[16];
    U scatter[16][8];
} Row;
typedef struct {
    Row rows[256];
    U buckets[32768];
    U object[(BUCKETS+1024)/4];
} Fixture;
_Static_assert(sizeof(Fixture)<(1<<19),"fixture overflow");
#ifdef __wasm__
#define F ((Fixture*)DATA)
#else
#ifndef FULL_IMAGE
uint8_t *g_mem;
#endif
static Fixture fixture __attribute__((section(".fixture")));
#define F (&fixture)
#endif
#ifdef FULL_IMAGE
#include "runtime.h"
static Thread thread;
#define state thread.cpu
#else
static CPU state;
#endif
static U random_word(U *s){return *s=*s*1664525u+1013904223u;}
U prepare(void){
    U seed=1;
    state.fcw=0x37f;
    for(U j=0;j<256;j++){
        Row *r=F->rows+j;
        for(U i=0;i<16;i++){
            r->a[i]=(int)random_word(&seed)*0x1p-28f;
            r->b[i]=((random_word(&seed)>>9)+1)*0x1p-18f;
            r->output[i]=0;
        }
        for(U i=0;i<4;i++)r->mask[i]=random_word(&seed);
        r->ret=0;
        r->pair[0]=j;r->pair[1]=0;
        F->buckets[j]=j%5?(U)r->node:0;
        for(U i=0;i<3;i++){
            r->node[i][0]=j;
            r->node[i][1]=i==j%4?0:1;
            r->node[i][2]=i<2?(U)r->node[i+1]:0;
        }
        r->batch[1]=1+j%4;r->batch[2]=(U)r->a;r->batch[3]=(U)r->keys;
        for(U i=0;i<4;i++){
            r->keys[2*i]=random_word(&seed);r->keys[2*i+1]=i;
            U *node=&F->object[4*i];
            node[0]=i;node[1]=(i<<16)|((i+4)<<24);node[2]=0;
            F->object[BUCKETS/4+i]=(U)node;
        }
    }
    return (U)F;
}
U footprint(void){return sizeof(Fixture);}
#ifdef ORIGINAL
typedef U (*C2)(U,U);
typedef U (*C4)(U,U,U,U);
typedef U (__attribute__((thiscall)) *T2)(U,U,U);
typedef U (__attribute__((thiscall)) *T1)(U,U);
#define CDECL2(name,a,b) ((C2)PC_##name)(a,b)
#define CDECL4(name,a,b,d,e) ((C4)PC_##name)(a,b,d,e)
#define THIS2(name,x,a,b) ((T2)PC_##name)(x,a,b)
#define THIS1(name,x,a) ((T1)PC_##name)(x,a)
#else
#ifdef FULL_IMAGE
// invoke pushes the guest return PC. The callee sees the same stack as
// the standalone lift. Both use the same Stage 2 fixture and arguments.
#define START() (state.esp=(U)(sp+1))
static U dispatch_case(U pc){
    if(invoke(&thread,pc,pc,0))__builtin_trap();
    return state.eax;
}
#define EXEC(name) dispatch_case(PC_##name)
#else
#define START() (state.esp=(U)sp,sp[0]=0)
#define EXEC(name) (FN_##name(&state),state.eax)
#endif
#define CDECL2(name,a,b) (START(),sp[1]=(a),sp[2]=(b),EXEC(name))
#define CDECL4(name,a,b,d,e) (START(),sp[1]=(a),sp[2]=(b),sp[3]=(d),sp[4]=(e),EXEC(name))
#define THIS2(name,x,a,b) (state.ecx=(x),CDECL2(name,a,b))
#define THIS1(name,x,a) (state.ecx=(x),START(),sp[1]=(a),EXEC(name))
#ifndef __wasm__
static U stack[2048] __attribute__((aligned(16)));
#endif
#endif
#define LOOP(name,expr) case ID_##name:for(U j=0;j<n;j++){Row *r=F->rows+(j&255);expr;}break
__attribute__((noinline)) void run(U id,U n){
#ifndef ORIGINAL
#ifdef __wasm__
    U *sp=(U*)(DATA+(1<<19)+4096);
#else
    U *sp=stack+1024;
#endif
#endif
    switch(id){
        LOOP(root,r->ret=CDECL2(root,(U)r->output,(U)r->b));
        LOOP(vector,r->ret=THIS2(vector,(U)r->a,(U)r->output,(U)r->b));
        LOOP(matrix,r->ret=THIS2(matrix,(U)r->a,(U)r->output,(U)r->b));
        LOOP(mask,r->ret=CDECL4(mask,(U)r->output,(U)r->mask,(U)r->a,(U)r->b));
        LOOP(lookup,r->ret=THIS2(lookup,(U)F->buckets,r->pair[0],r->pair[1]));
        LOOP(scatter,F->object[DEST/4]=(U)r->scatter; (void)THIS1(scatter,(U)F->object,(U)r->batch));
    }
}
#ifndef __wasm__
static void writeall(const void *p,U n){
    while(n){
        int count;
        __asm__ volatile("int $0x80":"=a"(count):"a"(4),"b"(1),"c"(p),"d"(n):"memory");
        if(count<=0)__builtin_trap();
        p=(const char*)p+count;n-=count;
    }
}
static U now(void){
    U t[2],rc;
    __asm__ volatile("int $0x80":"=a"(rc):"a"(265),"b"(1),"c"(t):"memory");
    if(rc)__builtin_trap();
    return t[0]*1000000000u+t[1];
}
void bench(void){
    __asm__ volatile("fninit");
    if(prepare()!=DATA)__builtin_trap();
    writeall(F,sizeof(*F));
    for(U id=0;id<CASES;id++){
        prepare();run(id,256);writeall(F,sizeof(*F));
        run(id,65536);
        U t=now();run(id,1<<20);t=now()-t;writeall(&t,4);
    }
    __asm__ volatile("int $0x80"::"a"(1),"b"(0));
}
#ifdef FULL_IMAGE
int __wrap_main(void){bench();return 0;}
#else
__asm__(".global _start\n_start: andl $-16,%esp\ncall bench\nud2");
#endif
#endif
