#define HOST
#include "platform.h"
#include <string.h>
#include <GLES2/gl2.h>
#include "bench.inc"
typedef void *P;

#define DLL __declspec(dllimport) __stdcall
P DLL LoadLibraryA(const char*);
P DLL GetProcAddress(void*,const char*);
U DLL CreateWindowExA(U,const char*,const char*,U,int,int,int,int,U,U,U,void*);
U DLL GetDC(U);
U DLL ReleaseDC(U,U);
U DLL DestroyWindow(U);
U DLL PeekMessageA(void*,U,U,U,U);
U DLL DispatchMessageA(void*);
U DLL ChoosePixelFormat(U,void*);
U DLL SetPixelFormat(U,U,void*);
U DLL SwapBuffers(U);
U DLL wglCreateContext(U);
U DLL wglMakeCurrent(U,U);
U DLL wglDeleteContext(U);
P DLL wglGetProcAddress(const char*);
static U hwnd,dc,ctx;
static void *lib;
static void *fetch(const char *name){
    void *fn=GetProcAddress(lib,name);
    if(!fn)fn=wglGetProcAddress(name);
    if(!fn){put(GetStdHandle(-11),name,strlen(name));fail();}
    return fn;
}
#include "gl.inc"
static void checkGL(void){
    U err=pglGetError();
    if(err){put(GetStdHandle(-11),"GL error ",9);print(err);fail();}
}
void PlatformOpen(int w,int h,const char*title){
    hwnd=CreateWindowExA(0,"STATIC",title,0x90000000,50,70,w,h,0,0,0,0);
    dc=GetDC(hwnd);
    // PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER, RGBA8.
    unsigned char pfd[40]={40,0,1,0,37,0,0,0,0,32,0,0,0,0,0,0,8,0,0,0,0,0,0,24,8};
    U id=ChoosePixelFormat(dc,pfd);
    if(!hwnd || !dc || !id || !SetPixelFormat(dc,id,pfd))fail();
    ctx=wglCreateContext(dc);
    if(!ctx || !wglMakeCurrent(dc,ctx))fail();
    lib=LoadLibraryA("opengl32.dll");
    if(!lib)fail();
    bind_gl();
    const char*gpu=(const char*)pglGetString(GL_RENDERER);
    put(GetStdHandle(-11),gpu,strlen(gpu));put(GetStdHandle(-11),"\n",1);
    int (__stdcall *interval)(int)=wglGetProcAddress("wglSwapIntervalEXT");
    if(!interval || !interval(0))fail();
    checkGL();
}
void PlatformSwap(void){
    checkGL();
    if(!SwapBuffers(dc))fail();
    U msg[16];
    while(PeekMessageA(msg,0,0,0,1))DispatchMessageA(msg);
}
void PlatformClose(void){
    checkGL();
    if(!wglMakeCurrent(0,0)||!wglDeleteContext(ctx)||!ReleaseDC(hwnd,dc)||!DestroyWindow(hwnd))fail();
    put(GetStdHandle(-11),"Window closed successfully\n",27);
}
static U pixels[450][800];
static void capture(void){
    pglReadPixels(0,0,800,450,GL_RGBA,GL_UNSIGNED_BYTE,pixels);
    checkGL();
    for(int y=449;y>=0;y--){
        for(int x=0;x<800;x++)pixels[y][x]|=0xff000000;
        put(file,pixels[y],3200);
    }
}
