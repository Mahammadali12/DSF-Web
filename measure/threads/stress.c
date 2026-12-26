#include "test.h"
enum { N=1000000, BATCH=1<<17, ROUNDS=9 };
static pthread_mutex_t critical;
static U protectedCount;
static _Atomic U atomicCount;
static Event request,reply,consumed;
static int directRPC;
static U gate,waits[2],spins,fallback,notifies[2];
static struct { U a,b,out,result; } rpc;
static void update(void){
    atomic_fetch_add_explicit(&atomicCount,1,memory_order_relaxed);
    CHECK(!pthread_mutex_lock(&critical));
    U tmp=protectedCount;
    CHECK(!pthread_mutex_lock(&critical));
    protectedCount=tmp+1;
    CHECK(!pthread_mutex_unlock(&critical));
    CHECK(!pthread_mutex_unlock(&critical));
}
// The first inner call is forwarded while the lifted caller's guest frame
// stays live on its stack. Remaining calls use its local indirect table.
void remote(CPU *c){
    U *s=(U*)c->esp;
    int n=++gate;
    rpc.a=c->ecx;rpc.b=s[2];rpc.out=s[1];
    notifies[0]+=post(&request,n);
    update();
    waits[0]+=await(&reply,n);
    CHECK(rpc.result==s[1]);
    c->eax=rpc.result;c->esp+=12;c->eip=s[0];
    atomic_store_explicit(&consumed.value,n,memory_order_release);
}
static void *serve(void *limit){
    CHECK(!emscripten_is_main_browser_thread());
    CPU c={0}; U stack[128]={0},*s=stack+100;
    for(int n=atomic_load(&consumed.value)+1;n<=(int)limit;n++){
        waits[1]+=await(&request,n);
        CHECK(atomic_load(&request.value)==n);
        c.esp=(U)s;c.ecx=rpc.a;
        s[0]=PC_matrix;s[1]=rpc.out;s[2]=rpc.b;
        if(directRPC)FN_vector(&c);
        else DISPATCH_CALL(&c,PC_vector);
        CHECK(c.eip==PC_matrix && c.esp==(U)(s+3) && c.eax==s[1]);
        rpc.result=c.eax;
        update();
        notifies[1]+=post(&reply,n);
        // Bounded spin with atomic loads. Sleep briefly on contention to
        // avoid starving the caller on an oversubscribed host.
        int count=0;
        while(atomic_load_explicit(&consumed.value,memory_order_acquire)<n){
            spins++;
            if(++count==4096){
                __builtin_wasm_memory_atomic_wait32((int*)&consumed.value,n-1,50000);
                fallback++;count=0;
            }
        }
    }
    return 0;
}
static void benchmark(void){
    Context t={0};
    setup(&t,3);
    for(int r=-1;r<ROUNDS;r++)for(int j=0;j<2;j++){
        int mode=(r+j)&1;
        double start=now();
        if(mode){
            for(int i=0;i<BATCH;i++){args(&t);indirect(&t.c);}
        }else{
            for(int i=0;i<BATCH;i++){args(&t);FN_matrix(&t.c);}
        }
        double elapsed=now()-start;
        verify(&t);
        if(r>=0)LOG("bench %d %d %d %.6f\n",r,mode,BATCH*CALLS,elapsed);
    }
}
void stress(void){
    pthread_mutexattr_t attr;
    CHECK(!pthread_mutexattr_init(&attr));
    CHECK(!pthread_mutexattr_settype(&attr,PTHREAD_MUTEX_RECURSIVE));
    CHECK(!pthread_mutex_init(&critical,&attr));
    pthread_t b;
    CHECK(!pthread_create(&b,0,serve,(void*)N));
    Context t={0};
    double start=now();
    for(int n=1;n<=N;n++){
        setup(&t,n);args(&t);nested(&t.c);verify(&t);
    }
    CHECK(!pthread_join(b,0));
    double elapsed=now()-start;
    CHECK(protectedCount==2*N && atomicCount==2*N && gate==N && consumed.value==N);
    CHECK(waits[0] && waits[1] && spins);
    LOG("stress %u %u %u %u %u %u %u %u %u %.6f\n",gate,protectedCount,atomicCount,waits[0],waits[1],notifies[0],notifies[1],spins,fallback,elapsed);
    benchmark();
    // Change only the remote vector dispatch. Keep the other three calls,
    // mutex operations, reply path and spin acknowledgement identical.
    enum { SAMPLES=16384, EXTRA=2*ROUNDS*SAMPLES };
    // Continue sequence numbers on the same channels using a new server.
    CHECK(!pthread_create(&b,0,serve,(void*)(N+EXTRA)));
    for(int r=0;r<ROUNDS;r++)for(int j=0;j<2;j++){
        directRPC=(r+j)&1;
        start=now();
        for(int i=0;i<SAMPLES;i++){
            setup(&t,i);args(&t);nested(&t.c);verify(&t);
        }
        LOG("rpc %d %d %d %.6f\n",r,!directRPC,SAMPLES,now()-start);
    }
    CHECK(!pthread_join(b,0));
    CHECK(gate==N+EXTRA && protectedCount==gate*2 && atomicCount==gate*2);
    LOG("combined %u %u %u\n",gate,protectedCount,atomicCount);
}
