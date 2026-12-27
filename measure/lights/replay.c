// Diagnostic builds only. Replay each logical draw immediately, before
// accepting another draw. Capture from the current framebuffer, not a copy
// of the CPU shadow geometry. Both backends see identical call boundaries.
#include "replay.h"
#ifdef REPAIRED
#include "desktop.h"
#define DrawRectangleLines desktop_outline
#endif
#ifdef __wasm__
#include <GLES3/gl3.h>
#include <emscripten.h>
EM_JS(void,save,(const char *p,U n),{Module.parts.push(HEAPU8.slice(p,p+n));});
#define output(p,n) save((const char*)(p),n)
#else
#define API __declspec(dllimport) __stdcall
void API glReadPixels(int,int,int,int,U,U,void*);
void API glGetIntegerv(U,int*);
void API glGetTexParameteriv(U,U,int*);
U API glGetError(void);
U API CreateFileA(const char*,U,U,void*,U,U,U);
U API CloseHandle(U);
U API WriteFile(U,const void*,U,U*,void*);
U API FlushFileBuffers(U);
void API ExitProcess(U);
static U file;
static void output(const void*p,U n){
    if(!file)file=CreateFileA("wine.draws",0x40000000,0,0,2,128,0);
    U done;
    if(!WriteFile(file,p,n,&done,0) || done!=n)ExitProcess(78);
}
#endif
typedef U Quad __attribute__((vector_size(16)));
static Quad buf[800*450/4];
static int frame=-1,on,screen,lines,serial,tex[4],rect[4];
static void state(Texture2D t){
    rlEnableTexture(t.id);
    for(int k=0;k<4;k++)glGetTexParameteriv(0xde1,0x2800+k,&tex[k]);
    rlDisableTexture();
}
static void snapshot(int type,int full){
    if(!on || (frame!=0 && !screen) || (lines>0 && type!=10))return;
    rlDrawRenderBatchActive();
    int gl[5]={0};
    glGetIntegerv(0x8009,gl); // RGB equation
    glGetIntegerv(0x883d,gl+1); // alpha equation
    glGetIntegerv(0x80c9,gl+2);
    glGetIntegerv(0x80c8,gl+3);
    glReadPixels(0,0,800,450,0x1908,0x1401,buf);
    gl[4]=glGetError();
    Quad rgb={0},alpha={0};
    for(U i=0;i<sizeof buf/sizeof *buf;i++){
        Quad v=buf[i];
        rgb=(rgb*16777619u)^(v&0xffffffu);
        alpha=(alpha*16777619u)^(v>>24);
    }
    int hdr[]={frame,++serial,screen,type,full};
    output(hdr,sizeof hdr);output(gl,sizeof gl);output(tex,sizeof tex);
    output(rect,sizeof rect);output(&rgb,sizeof rgb);output(&alpha,sizeof alpha);
    if(full)output(buf,sizeof buf);
}
int ReplayBenchConfig(int i){
    if(i==2){
        ++frame;screen=lines=serial=0;
        on=frame==0 || frame==5 || frame==17;
    }
    return BenchConfig(i);
}
void ReplayBeginDrawing(void){BeginDrawing();screen=1;}
void ReplayClearBackground(Color c){ClearBackground(c);snapshot(1,0);}
void ReplayDrawCircleGradient(int x,int y,float r,Color a,Color b){
    DrawCircleGradient(x,y,r,a,b);snapshot(2,serial==1);
}
void ReplayDrawTriangleFan(const Vector2 *p,int n,Color c){
    DrawTriangleFan(p,n,c);snapshot(3,0);
}
void ReplayDrawTextureRec(Texture2D t,Rectangle r,Vector2 pos,Color c){
    if(on){
        rlDrawRenderBatchActive();
        // Isolate the second discrepancy by changing exactly the sampler
        // on subsequent diagnostic frames. Keep frame zero untouched.
#ifndef REPAIRED
        if(frame>0 && screen && r.height>0)SetTextureWrap(t,TEXTURE_WRAP_REPEAT);
#endif
        state(t);
    }
    DrawTextureRec(t,r,pos,c);
    snapshot(r.height>0?4:5,screen);
}
void ReplayDrawCircle(int x,int y,float r,Color c){DrawCircle(x,y,r,c);snapshot(6,0);}
void ReplayDrawRectangleRec(Rectangle r,Color c){DrawRectangleRec(r,c);snapshot(7,lines==0);}
void ReplayDrawRectangleLines(int x,int y,int w,int h,Color c){
    rect[0]=x;rect[1]=y;rect[2]=w;rect[3]=h;
    DrawRectangleLines(x,y,w,h,c);snapshot(8,1);lines++;
}
void ReplayDrawText(const char*s,int x,int y,int h,Color c){DrawText(s,x,y,h,c);snapshot(9,0);}
void ReplayEndDrawing(void){
    snapshot(10,1);
#ifndef __wasm__
    if(frame==17 && (!FlushFileBuffers(file)||!CloseHandle(file)))ExitProcess(78);
#endif
    EndDrawing();
}
