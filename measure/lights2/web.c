#include "platform.h"
#include <emscripten.h>
#include <emscripten/html5.h>
#include <GLES2/gl2.h>
#include <stdlib.h>
double host_ms;
static EMSCRIPTEN_WEBGL_CONTEXT_HANDLE ctx;
void PlatformOpen(int w,int h,const char*title){
    EmscriptenWebGLContextAttributes a;
    emscripten_webgl_init_context_attributes(&a);
    a.majorVersion=2;
    a.alpha=false;
    a.antialias=false;
    a.depth=true;
    a.stencil=true;
    a.preserveDrawingBuffer=false;
    ctx=emscripten_webgl_create_context("#canvas",&a);
    if(w!=800 || h!=450 || ctx<=0 || emscripten_webgl_make_context_current(ctx))abort();
}
void PlatformSwap(void){
    // The browser presents the default buffer on return to the event loop.
    if(glGetError()!=GL_NO_ERROR)abort();
}
void PlatformClose(void){
    if(glGetError()!=GL_NO_ERROR || emscripten_webgl_destroy_context(ctx))abort();
}
static unsigned pixels[450][800];
void capture_screen(void){
    glReadPixels(0,0,800,450,GL_RGBA,GL_UNSIGNED_BYTE,pixels);
    if(glGetError())abort();
    for(int y=0;y<225;y++)for(int x=0;x<800;x++){
        unsigned tmp=pixels[y][x];
        pixels[y][x]=pixels[449-y][x]|0xff000000;
        pixels[449-y][x]=tmp|0xff000000;
    }
    EM_ASM({Module.parts.push(HEAPU8.slice($0,$0+$1));},pixels,sizeof pixels);
}
