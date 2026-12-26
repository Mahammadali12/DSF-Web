#include "test.h"
// One native game main, Present, three polling job threads and one render
// consumer. The browser thread does not run any of these loops.
enum { CAP=3, TOTAL=FRAMES+CAP+1, MAX_SLEEP=20000 };
typedef struct {
    double request,mainWake,ack,mainStart,mainEnd,presentWake,submit,pickup,release,
           presentStart,presentEnd,fillEnd,reserved,copied,published,received,checked,freed;
    int mainBlocked,presentBlocked,jobBlocked,renderBlocked,full,depth;
} Frame;
static Frame f[TOTAL];
static Event request,ack,job[3],finished,stop,head,tail,pressure,ready[3],renderReady;
static struct { U seq,len; _Alignas(64) U data[MAX_BYTES/4]; } ring[CAP];
static U source[MAX_BYTES/4];
static double sleeps[3][MAX_SLEEP];
static int completed[3],nsleep[3];
static U response;
static int who(int i){return schedule[i%(sizeof(schedule)/sizeof(*schedule))];}
static void work(int n,int seed){
    Context t={0};setup(&t,seed);
    for(int j=0;j<n;j++){
        t.a[0]=1+(j&15);args(&t);indirect(&t.c);
    }
    verify(&t);
}
static void *worker(void *p){
    CHECK(!emscripten_is_main_browser_thread());
    int w=(int)p,last=0,zero=0;
    post(ready+w,1);
    while(!atomic_load(&stop.value)){
        int n=atomic_load_explicit(&job[w].value,memory_order_acquire);
        if(n==last){
            double start=now();
            CHECK(__builtin_wasm_memory_atomic_wait32(&zero,0,1000000)==2);
            CHECK(nsleep[w]<MAX_SLEEP);
            sleeps[w][nsleep[w]++]=now()-start;
            continue;
        }
        Frame *r=f+n-1;
        r->pickup=now();
        CHECK(n>last && who(n-1)==w);
        last=n;
        Context t={0};setup(&t,n);
        for(int j=0;j<256;j++){args(&t);indirect(&t.c);}
        verify(&t);
        response=(U)t.out[0];
        completed[w]++;
        r->release=now();
        post(&finished,n);
    }
    return NULL;
}
static inline U pattern(U n,U j){return (n*2654435761u)^(j*2246822519u);}
static U bytes(int i){return sizes[i%FRAMES];}
static void publish(int i){
    Frame *r=f+i;
    U n=i+1,len=bytes(i);
    for(U j=0;j<len/4;j++)source[j]=pattern(n,j);
    r->fillEnd=now();
    int used=i-atomic_load_explicit(&tail.value,memory_order_acquire);
    CHECK(used>=0 && used<=CAP);
    r->depth=used;
    if(used==CAP){
        r->full=1;
        if(n==TOTAL)post(&pressure,1);
        await(&tail,n-CAP);
    }
    r->reserved=now();
    int s=i%CAP;
    ring[s].seq=n;ring[s].len=len;
    memcpy(ring[s].data,source,len);
    r->copied=now();
    post(&head,n);
    r->published=now();
}
static void *render(void *p){
    CHECK(!emscripten_is_main_browser_thread());
    post(&renderReady,1);
    for(int i=0;i<TOTAL;i++){
        // Hold the consumer after the measured frames to force one full
        // ring, then ensure the fourth publication waits for free space.
        if(i==FRAMES){
            await(&pressure,1);
            int zero=0;
            __builtin_wasm_memory_atomic_wait32(&zero,0,1000000);
        }
        Frame *r=f+i;
        r->renderBlocked=await(&head,i+1);
        r->received=now();
        int s=i%CAP;
        CHECK(ring[s].seq==i+1 && ring[s].len==bytes(i));
        U bad=0;
        for(U j=0;j<bytes(i)/4;j++)bad|=ring[s].data[j]^pattern(i+1,j);
        CHECK(!bad);
        r->checked=now();
        post(&tail,i+1);
        r->freed=now();
    }
    return NULL;
}
static void *present(void *p){
    CHECK(!emscripten_is_main_browser_thread());
    for(int w=0;w<3;w++)await(ready+w,1);
    await(&renderReady,1);
    for(int i=0;i<FRAMES;i++){
        Frame *r=f+i;
        int n=i+1;
        r->request=now();
        post(&request,n);
        r->presentBlocked=await(&ack,n);
        r->presentWake=now();
        CHECK(atomic_load(&ack.value)==n);
        r->jobBlocked=await(&finished,n);
        r->presentStart=now();
        CHECK(atomic_load(&finished.value)==n);
        Context ref={0};setup(&ref,n);args(&ref);FN_matrix(&ref.c);
        CHECK(response==(U)ref.out[0]);
        work(21500,n+1);
        r->presentEnd=now();
        publish(i);
    }
    await(&tail,FRAMES);
    for(int i=FRAMES;i<TOTAL;i++)publish(i);
    await(&tail,TOTAL);
    return NULL;
}
void frames(void){
    pthread_t workers[3],renderThread,presentThread;
    for(int w=0;w<3;w++)CHECK(!pthread_create(workers+w,0,worker,(void*)w));
    CHECK(!pthread_create(&renderThread,0,render,0));
    CHECK(!pthread_create(&presentThread,0,present,0));
    for(int i=0;i<FRAMES;i++){
        Frame *r=f+i;
        int n=i+1;
        r->mainBlocked=await(&request,n);
        r->mainWake=now();
        CHECK(atomic_load(&request.value)==n);
        r->ack=now();
        post(&ack,n);
        r->submit=now();
        atomic_store_explicit(&job[who(i)].value,n,memory_order_release);
        r->mainStart=now();
        work(21000,n);
        r->mainEnd=now();
    }
    CHECK(!pthread_join(presentThread,0));
    CHECK(!pthread_join(renderThread,0));
    post(&stop,1);
    for(int w=0;w<3;w++){
        CHECK(!pthread_join(workers[w],0));
        LOG("worker %d %d %d\n",w,completed[w],nsleep[w]);
        for(int j=0;j<nsleep[w];j++)LOG("sleep %d %.6f\n",w,sleeps[w][j]);
    }
    CHECK(completed[0]+completed[1]+completed[2]==FRAMES && head.value==TOTAL && tail.value==TOTAL);
    CHECK(f[TOTAL-1].full);
    LOG("fields seq bytes worker mainBlocked presentBlocked jobBlocked renderBlocked full depth request mainWake ack mainStart mainEnd presentWake submit pickup release presentStart presentEnd fillEnd reserved copied published received checked freed\n");
    for(int i=0;i<TOTAL;i++){
        Frame *r=f+i;
        LOG("%s %d %u %d %d %d %d %d %d %d",i<FRAMES?"frame":"pressure",i+1,bytes(i),who(i),
            r->mainBlocked,r->presentBlocked,r->jobBlocked,r->renderBlocked,r->full,r->depth);
        LOG(" %.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f\n",
            r->request,r->mainWake,r->ack,r->mainStart,r->mainEnd,r->presentWake,r->submit,r->pickup,
            r->release,r->presentStart,r->presentEnd,r->fillEnd,r->reserved,r->copied,r->published,
            r->received,r->checked,r->freed);
    }
}
