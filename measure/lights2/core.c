// Fixed-size, single-screen, external frame control. All matrix, projection,
// batch, font and framebuffer work belongs to the linked raylib guest.
#include "platform.h"
#include "raylib.h"
#include "raymath.h"
#define RPRAND_IMPLEMENTATION
#include "external/rprand.h"
typedef struct { int width,height; } Size;
static struct {
    struct { Size screen,render,currentFbo; struct {int x,y;} renderOffset;
             Matrix screenScale; bool usingFbo; } Window;
    struct {double current,previous,update;} Time;
} CORE;
bool isGpuReady;
extern void LoadFontDefault(void),UnloadFontDefault(void);
#include "rcore.inc"
void InitWindow(int w,int h,const char *title){
    PlatformOpen(w,h,title);
    CORE.Window.screen=CORE.Window.currentFbo=(Size){w,h};
    CORE.Window.screenScale=MatrixIdentity();
    rlglInit(w,h);
    isGpuReady=true;
    SetupViewport(w,h);
    int *loc=rlGetShaderLocsDefault();
    if(!loc || loc[RL_SHADER_LOC_VERTEX_POSITION]<0 || !rlGetShaderIdDefault())__builtin_trap();
    if(loc[RL_SHADER_LOC_VERTEX_NORMAL]==-1)
        loc[RL_SHADER_LOC_VERTEX_NORMAL]=RL_DEFAULT_SHADER_ATTRIB_LOCATION_NORMAL;
    LoadFontDefault();
    Rectangle r=GetFontDefault().recs[95];
    SetShapesTexture(GetFontDefault().texture,(Rectangle){r.x+1,r.y+1,r.width-2,r.height-2});
}
void EndDrawing(void){rlDrawRenderBatchActive();PlatformSwap();}
void CloseWindow(void){UnloadFontDefault();rlglClose();isGpuReady=false;PlatformClose();}
// Deterministic input clock, host times the loop.
double GetTime(void){static unsigned frame;return frame++/60.0;}
