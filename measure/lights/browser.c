#include <emscripten.h>
#include <stdio.h>
#include <stdlib.h>
#include "bench.h"
#include "raylib.h"
#include "rlgl.h"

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
});
EM_JS(void,record,(double ms,double interval),{Module.samples.push([ms,interval]);});
EM_ASYNC_JS(void,complete,(int status),{
    await Module.complete(status);
});
int BenchConfig(int i){return config(i);}
static U checked;
void BenchInspect(U frame,void*p,U stride,U vertexBytes,U countOff,U start){
    if(!config(2))return;
    if(checked++!=frame || vertexBytes!=32 || start>=countOff || countOff>=stride)abort();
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
    rlDrawRenderBatchActive();
    Image img=LoadImageFromScreen();
    if(!img.data || img.width!=800 || img.height!=450 || img.format!=PIXELFORMAT_UNCOMPRESSED_R8G8B8A8)abort();
    append(img.data,800*450*4);
    UnloadImage(img);
}
void BenchLoop(FrameFn tick){
    gpu();
    U n=config(3);
    if(!config(2))for(U i=0;i<12;i++){vsync();tick(i);}
    vsync();
    for(U i=0;i<n;i++){
        double start=emscripten_get_now();
        tick(i);
        double end=emscripten_get_now();
        vsync();
        record(end-start,emscripten_get_now()-start);
    }
    if(config(2) && checked!=n)abort();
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
