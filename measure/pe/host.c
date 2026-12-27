// Only loads the fixed, import-free image produced by makepe.sh.
#define _GNU_SOURCE
#include <assert.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <time.h>
#include <stdint.h>
#include "image.h"
#ifdef SAMPLE
#include "samples.c"
#endif
typedef unsigned U;
#ifdef TRANSLATED
extern U run(U,U,U,U);
#else
static U run(U lane,U cw,U steps,U seed){
    U result=((U(*)(U,U,U,U))PE_ENTRY)(lane,cw,steps,seed);
    __asm__ volatile("fninit":::"memory");
    return result;
}
#endif
static pthread_barrier_t gate;
static U answer[2],mode,steps,seed;
static uint64_t now(void){
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC_RAW,&t);
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
static void *lane_main(void *arg){
    U lane=(U)arg;
#ifdef SAMPLE
    if(!lane)start();
#endif
    for(;;){
        pthread_barrier_wait(&gate);
        if(!steps){
#ifdef SAMPLE
            if(!lane)stop();
#endif
            return NULL;
        }
#ifdef SAMPLE
        if(!lane)
#endif
        answer[lane]=run(lane,mode,steps,seed);
        pthread_barrier_wait(&gate);
    }
}
int main(void){
    FILE *file=fopen(".bench/pe/image.bin","rb");
    assert(file && sizeof(void*)==4);
    void *p=mmap((void*)PE_BASE,PE_SIZE,PROT_READ|PROT_WRITE,
                 MAP_PRIVATE|MAP_FIXED_NOREPLACE|MAP_ANONYMOUS,-1,0);
    assert(p==(void*)PE_BASE && fread(p,1,PE_SIZE,file)==PE_SIZE);
    fclose(file);
#ifdef TRANSLATED
    assert(!mprotect((void*)PE_CODE,PE_LENGTH,PROT_NONE));
#else
    assert(!mprotect((void*)PE_CODE,PE_LENGTH,PROT_EXEC|PROT_READ));
#endif
    pthread_t workers[2];
    assert(!pthread_barrier_init(&gate,NULL,3));
    for(U i=0;i<2;i++)assert(!pthread_create(&workers[i],NULL,lane_main,(void*)i));
    while(scanf("%x%u%u",&mode,&steps,&seed)==3){
        assert(steps && (mode==0x7f || mode==0x27f));
        uint64_t t=now();
        pthread_barrier_wait(&gate);
        pthread_barrier_wait(&gate);
        uint64_t elapsed=now()-t;
        printf("%04x %u %u %08x %08x %llu\n",mode,steps,seed,answer[0],answer[1],
               (unsigned long long)elapsed);
        fflush(stdout);
    }
    steps=0;
    pthread_barrier_wait(&gate);
    for(U i=0;i<2;i++)assert(!pthread_join(workers[i],NULL));
}
