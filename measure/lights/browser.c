#include <emscripten.h>
#include <stdio.h>
#include <stdlib.h>
#include "bench.h"
#ifdef STATIC_RAYLIB
extern double host_ms;
void capture_screen(void);
EM_JS(void,detail,(double host,double tick),{
    Module.split.push([host,tick,document.hasFocus(),document.visibilityState]);
});
#else
#include "raylib.h"
#include "rlgl.h"
#endif

EM_JS(int,config,(int i),{return Module.params[i];});
EM_ASYNC_JS(void,vsync,(void),{
    await new Promise(resolve => requestAnimationFrame(resolve));
});
EM_JS(void,append,(const char *p,U n),{Module.parts.push(HEAPU8.slice(p,p+n));});
EM_JS(void,gpu,(void),{
    const gl=Module.canvas.getContext("webgl2");
    const info=gl.getExtension("WEBGL_debug_renderer_info");
    if(!info)throw Error("unidentified WebGL implementation");
    const device=gl.getParameter(info.UNMASKED_RENDERER_WEBGL);
    if(/SwiftShader|llvmpipe/i.test(device))throw Error(device);
    console.log("GPU "+device);
    Module.framesDone=0;
    Module.pixel=new Uint8Array(4);
    Module.hidden=document.hidden;
    document.addEventListener("visibilitychange",()=>{if(document.hidden)Module.hidden=true;});
});
EM_JS(void,verify_frame,(void),{
    const c=Module.canvas,rect=c.getBoundingClientRect(),gl=c.getContext("webgl2");
    if(Module.hidden || document.visibilityState!=="visible" || rect.left<0 || rect.top<0 ||
       rect.right>innerWidth || rect.bottom>innerHeight || rect.width<800 || rect.height<450 ||
       gl.drawingBufferWidth!==800 || gl.drawingBufferHeight!==450 || gl.isContextLost())
        throw Error("hidden, clipped or invalid frame "+Module.framesDone+" "+JSON.stringify(rect));
    // Force completion on the default framebuffer, including the final draw.
    // Check for lost or incomplete output in addition to the guest frame index.
    if(gl.getParameter(gl.FRAMEBUFFER_BINDING)!==null)throw Error("offscreen");
    gl.readPixels(8,441,1,1,gl.RGBA,gl.UNSIGNED_BYTE,Module.pixel);
    const error=gl.getError();
    if(error || !Module.pixel.some(v=>v))throw Error("readback "+error);
    Module.framesDone++;
});
EM_JS(void,record,(double ms,double interval),{Module.samples.push([ms,interval]);});
EM_ASYNC_JS(void,complete,(int status),{
    await Module.complete(status);
});
int BenchConfig(int i){return config(i);}
static U checked;
void BenchInspect(U frame,void*p,U stride,U vertexBytes,U countOff,U start){
    if(checked++!=frame || vertexBytes!=32 || start>=countOff || countOff>=stride)abort();
    if(!config(2))return;
#ifdef REPLAY
    return; // the per-draw log replaces the ordinary capture
#endif
    for(int i=0;i<config(1);i++){
        char*base=(char*)p+stride*i;
        U n=*(U*)(base+countOff);
        if(!n || n>(U)config(0)*3 || start+32*n>countOff)abort();
        append((char*)&n,4);
        append(base+start,32*n);
    }
#ifdef STATIC_RAYLIB
    capture_screen();
#else
    rlDrawRenderBatchActive();
    Image img=LoadImageFromScreen();
    if(!img.data || img.width!=800 || img.height!=450 || img.format!=PIXELFORMAT_UNCOMPRESSED_R8G8B8A8)abort();
    append(img.data,800*450*4);
    UnloadImage(img);
#endif
}
void BenchLoop(FrameFn tick){
    gpu();
    U n=config(3);
    if(!config(2)){
        for(U i=0;i<12;i++){vsync();tick(i);verify_frame();}
        if(checked!=12)abort();
        checked=0;
    }
    vsync();
    for(U i=0;i<n;i++){
#ifdef STATIC_RAYLIB
        host_ms=0;
#endif
        double start=emscripten_get_now();
        tick(i);
#ifdef STATIC_RAYLIB
        double drawn=emscripten_get_now();
#endif
#ifndef REPLAY
        verify_frame();
#endif
        double end=emscripten_get_now();
#ifdef STATIC_RAYLIB
        detail(host_ms,drawn-start);
#endif
        vsync();
        record(end-start,emscripten_get_now()-start);
    }
    if(checked!=n)abort();
}
int BenchFinish(int status){fflush(NULL);return status;}
void finish(U status){complete(status);}
#ifdef DIRECT
int lights_main(void);
int main(void){
    int result=BenchFinish(lights_main());
    finish(result);
    return result;
}
#endif
