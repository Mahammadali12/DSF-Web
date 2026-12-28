// Bounded lifetime allocator for the default font, checkerboard and GL batch.
// No per-frame allocations. Storage is reclaimed on process teardown.
#include "platform.h"
#include <string.h>
#include <math.h>
static _Alignas(16) unsigned char pool[2<<20];
static U used;
void *ArenaAlloc(U n){
    if(n>sizeof pool-used)__builtin_trap();
    void *p=pool+used;
    used+=(n+15)&~15u;
    return p;
}
void *ArenaZero(U n,U size){
    if(size && n>sizeof pool/size)__builtin_trap();
    return ArenaAlloc(n*size);
}
void ArenaFree(void *p){
    if(p && (U)p-(U)pool>=used)__builtin_trap();
}
#ifdef _WIN32
int _fltused;
void *memcpy(void*d,const void*s,U n){
    for(U i=0;i<n;i++)((unsigned char*)d)[i]=((const unsigned char*)s)[i];
    return d;
}
void *memset(void*d,int v,U n){
    for(U i=0;i<n;i++)((unsigned char*)d)[i]=v;
    return d;
}
U strlen(const char*s){U n=0;while(s[n])n++;return n;}
int abs(int i){return i<0?-i:i;}
float fabsf(float x){return __builtin_fabsf(x);}
#endif
#ifdef _WIN32
void *memmove(void*d,const void*s,U n){
    if((U)d<=(U)s)return memcpy(d,s,n);
    while(n){n--;((unsigned char*)d)[n]=((const unsigned char*)s)[n];}
    return d;
}
// These resolve references in discarded sections only. Check the final link.
void *calloc(U n,U size){return ArenaZero(n,size);}
void free(void*p){ArenaFree(p);}
char *strcpy(char*d,const char*s){return memcpy(d,s,strlen(s)+1);}
int strcmp(const char*a,const char*b){while(*a && *a==*b)a++,b++;return (unsigned char)*a-(unsigned char)*b;}
char *strstr(const char*a,const char*b){
    for(;*a;a++){
        U i=0;while(b[i] && a[i]==b[i])i++;
        if(!b[i])return (char*)a;
    }
    return *b?0:(char*)a;
}
double log(double x){__builtin_trap();}
#undef floor
double floor(double x){__builtin_trap();}
float fminf(float a,float b){return a<b?a:b;}
float fmaxf(float a,float b){return a>b?a:b;}
#endif
