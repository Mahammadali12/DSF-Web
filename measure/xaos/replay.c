/* Fixed input/output driver for XaoS 3.7, GPL-2.0-or-later. */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <float.h>
#include <ui.h>
#include <filter.h>
#include <fractal.h>
#include <ui_helper.h>
#include <xthread.h>

_Static_assert(sizeof(number_t)==12 && LDBL_MANT_DIG==64,"need i386 extended");
enum { W=320, H=180, N=60 };
static unsigned char pixels[W*H*4];
static unsigned short engine_cw;
static unsigned cw[2], ids[2];
static HANDLE handles[2];
static void observe(void *unused,struct taskinfo *who,int a,int b) {
    int n=who->n;
    unsigned short sw;
    // Propagate the control word chosen in make_fractalc to an existing worker.
    if(n && !handles[n]) __asm__ volatile("fldcw %0"::"m"(engine_cw));
    __asm__ volatile("fnstcw %0":"=m"(sw));
    cw[n]=sw;
    ids[n]=GetCurrentThreadId();
    if(!handles[n]) handles[n]=OpenThread(THREAD_QUERY_INFORMATION,FALSE,ids[n]);
}
static unsigned long long cpu(HANDLE h) {
    FILETIME start,end,k,u;
    if(!(h ? GetThreadTimes(h,&start,&end,&k,&u) :
             GetProcessTimes(GetCurrentProcess(),&start,&end,&k,&u))) exit(49);
    return (((unsigned long long)k.dwHighDateTime<<32)+k.dwLowDateTime)+
           (((unsigned long long)u.dwHighDateTime<<32)+u.dwLowDateTime);
}
static int progress(struct uih_context *c,int display,const char *text,float pct){return 0;}

int bench(void) {
    FILE *log=fopen("clock.csv","w");
    FILE *out=fopen("pixels.bin","wb");
    if(!log || !out || nthreads!=2 || !ethreads) return 31;
    setbuf(log,NULL);
    struct palette *p=createpalette(0,0,TRUECOLOR,0,0,NULL,NULL,NULL,NULL,NULL);
    struct image *im=create_image_mem(W,H,2,p,1,1);
    if(!im || im->bytesperpixel!=4) return 32;
    uih_context *c=uih_mkcontext(0,im,progress,NULL,NULL);
    if(!c) return 33;
    __asm__ volatile("fnstcw %0":"=m"(engine_cw));
    uih_constantframetime(c,33333);
    uih_setfastmode(c,0);
    uih_setguessing(c,0);
    uih_setincoloringmode(c,1);
    uih_setmaxiter(c,170);
    c->fcontext->slowmode=1;
    RECT rect={0,0,W,H};
    DWORD style=WS_OVERLAPPED|WS_CAPTION|WS_SYSMENU;
    AdjustWindowRect(&rect,style,0);
    HWND w=CreateWindowA("STATIC","XaoS 3.7 replay",style|WS_VISIBLE,CW_USEDEFAULT,CW_USEDEFAULT,
                         rect.right-rect.left,rect.bottom-rect.top,NULL,NULL,GetModuleHandle(NULL),NULL);
    if(!w || !GetClientRect(w,&rect) || rect.right!=W || rect.bottom!=H) return 34;
    HDC dc=GetDC(w);
    BITMAPINFO bi={0};
    bi.bmiHeader=(BITMAPINFOHEADER){sizeof(BITMAPINFOHEADER),W,-H,1,32,BI_RGB};
    LARGE_INTEGER freq,t0,t1;
    QueryPerformanceFrequency(&freq);
    number_t scale=0.65L;
    fprintf(log,"frame,cpu100ns,main100ns,worker100ns,ticks,freq,mainid,workerid,maincw,workercw\n");
    for(int frame=0;frame<N;frame++) {
        MSG msg;
        while(PeekMessage(&msg,NULL,0,0,PM_REMOVE)){TranslateMessage(&msg);DispatchMessage(&msg);}
        xth_function(observe,NULL,2);
        xth_sync();
        if(cw[0]!=engine_cw || cw[1]!=engine_cw || (engine_cw&0x300)!=0x300) return 40;
        if(!handles[0] || !handles[1] || ids[0]==ids[1])return 35;
        unsigned long long main0=cpu(handles[0]),worker0=cpu(handles[1]),process0=cpu(NULL);
        QueryPerformanceCounter(&t0);
        c->fcontext->s=(vinfo){-0.743643887037151L,0.13182590420533L,scale,scale};
        scale*=0.96L;
        uih_recalculate(c);
        uih_prepare_image(c);
        uih_drawwindows(c);
        if(c->interrupt || c->interruptiblemode || c->errstring) return 36;
        for(int y=0;y<H;y++) memcpy(pixels+y*W*4,im->currlines[y],W*4);
        QueryPerformanceCounter(&t1);
        unsigned long long cost=cpu(NULL)-process0,worker=cpu(handles[1])-worker0,main=cpu(handles[0])-main0;
        fprintf(log,"%d,%llu,%llu,%llu,%lld,%lld,%u,%u,%04x,%04x\n",frame,cost,main,worker,
                t1.QuadPart-t0.QuadPart,freq.QuadPart,ids[0],ids[1],cw[0],cw[1]);
        if(StretchDIBits(dc,0,0,W,H,0,0,W,H,pixels,&bi,DIB_RGB_COLORS,SRCCOPY)!=H)return 37;
        if(fwrite(pixels,1,sizeof(pixels),out)!=sizeof(pixels))return 38;
        uih_displayed(c);
    }
    ReleaseDC(w,dc);
    DestroyWindow(w);
    return fclose(out) || fclose(log) ? 39 : 0;
}
