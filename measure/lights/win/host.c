#define HOST
#include "bench.h"
#include "raylib.h"
#include "rlgl.h"
typedef unsigned long long Q;
#define API __declspec(dllimport) __stdcall
U API GetStdHandle(U);
U API WriteFile(U,const void*,U,U*,void*);
U API GetEnvironmentVariableA(const char*,char*,U);
U API QueryPerformanceCounter(Q*);
U API QueryPerformanceFrequency(Q*);
U API GetThreadTimes(U,Q*,Q*,Q*,Q*);
U API CreateFileA(const char*,U,U,void*,U,U,U);
U API CloseHandle(U);
U API FlushFileBuffers(U);
void API ExitProcess(U);
static void fail(void){ExitProcess(75);}
static void put(U fd,const void*p,U size){
    U done;
    if(!WriteFile(fd,p,size,&done,0) || done!=size)fail();
}
static void print(U v){
    char b[16]; U i=16;
    b[--i]=' ';
    do{b[--i]='0'+v%10;v/=10;}while(v);
    put(GetStdHandle(-11),b+i,16-i);
}
static U arg(const char *key){
    char b[16];
    U n=GetEnvironmentVariableA(key,b,16),v=0;
    if(!n || n>=16)fail();
    for(U i=0;i<n;i++)v=v*10+b[i]-'0';
    return v;
}
static U boxes,active,inspect,file,frames,checked;
static Q cpu(void){
    Q a,b,k,u;
    if(!GetThreadTimes(-2,&a,&b,&k,&u))fail();
    return k+u;
}
int BenchConfig(int i){
    if(!boxes){
        boxes=arg("BOXES");active=arg("LIGHTS");inspect=arg("CHECK");frames=arg("FRAMES");
        if(boxes<5 || boxes>4096 || !active || active>24 || !frames || frames>1000)fail();
    }
    return i==0?boxes:i==1?active:inspect;
}
void BenchInspect(U f,void*p,U stride,U vertexBytes,U countOff,U start){
    if(!inspect)return;
    if(checked++!=f || vertexBytes!=32 || countOff>=stride || start>=stride)fail();
    for(U i=0;i<active;i++){
        char*base=(char*)p+stride*i;
        U n=*(U*)(base+countOff);
        if(!n || n>boxes*3 || start+32*n>countOff)fail();
        put(file,&n,4);put(file,base+start,32*n);
    }
    rlDrawRenderBatchActive();
    Image im=LoadImageFromScreen();
    if(!im.data || im.width!=800 || im.height!=450 || im.format!=PIXELFORMAT_UNCOMPRESSED_R8G8B8A8)fail();
    put(file,im.data,800*450*4);
    UnloadImage(im);
}
void BenchLoop(FrameFn tick){
    Q freq,start,end,t0,t1;
    if(!QueryPerformanceFrequency(&freq))fail();
    if(inspect){
        file=CreateFileA("capture.bin",0x40000000,0,0,2,128,0);
        if(file==(U)-1)fail();
    }else for(U i=0;i<12;i++)tick(i);
    t0=cpu();QueryPerformanceCounter(&start);
    for(U i=0;i<frames;i++)tick(i);
    QueryPerformanceCounter(&end);t1=cpu();
    if(inspect && (checked!=frames || !FlushFileBuffers(file) || !CloseHandle(file)))fail();
    put(GetStdHandle(-11),"BENCH ",6);
    print(boxes);print(active);print(inspect);print(frames);
    print((U)(t1-t0));print((U)(end-start));print((U)freq);
    put(GetStdHandle(-11),"\n",1);
}
int BenchFinish(int status){
    char forced[2];
    if(!status && GetEnvironmentVariableA("FORCE_FAILURE",forced,sizeof forced)==1 && forced[0]=='1')
        status=37;
    U fd=GetStdHandle(-11);
    put(fd,"FINISH ",7);print(status);put(fd,"\n",1);
    // The harness redirects stdout and stderr to a regular file. Bench
    // records use synchronous WriteFile. CloseWindow flushes raylib logs.
    if(!FlushFileBuffers(fd))return 76;
    return status;
}
