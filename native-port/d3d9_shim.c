/*
 * d3d9_shim.c — Linux D3D9 -> OpenGL translation library
 * Part of the Driver: San Francisco native-port effort (Replace DirectX 9).
 *
 * Exposes the exact symbols Driver.exe imports from d3d9.dll:
 *   Direct3DCreate9, D3DPERF_BeginEvent, D3DPERF_EndEvent
 * and from d3dx9_36.dll:
 *   D3DXGetShaderConstantTable, D3DXCreateEffect, D3DXCreateTexture,
 *   D3DXCreateCubeTextureFromFileInMemoryEx,
 *   D3DXCreateVolumeTextureFromFileInMemoryEx, D3DXSaveSurfaceToFileA
 *
 * The IDirect3D9 / IDirect3DDevice9 COM vtables are implemented in D3D9
 * order. Core rendering methods map to SDL2 + OpenGL; the remainder are
 * safe stubs returning D3D_OK.
 *
 * Build:  gcc -shared -fPIC -o libd3d9.so d3d9_shim.c $(pkg-config --cflags --libs sdl2) -lGL
 */

#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
#include <GL/gl.h>
#include <SDL2/SDL.h>

typedef uint32_t DWORD;
typedef int32_t  HRESULT;
typedef int32_t  BOOL;
typedef uint32_t D3DCOLOR;
typedef void*    HWND;
typedef void*    HANDLE;
typedef struct { int x, y, w, h; } RECT;
typedef struct { DWORD dwWidth, dwHeight; float fRefreshRate; DWORD Format; } D3DDISPLAYMODE;

#ifndef TRUE
#define TRUE  1
#define FALSE 0
#endif

#define D3D_OK               0
#define D3DERR_INVALIDCALL   ((HRESULT)0x8876086C)
#define D3DERR_NOTAVAILABLE  ((HRESULT)0x8876086A)
#define D3DERR_OUTOFVIDEOMEMORY ((HRESULT)0x8876017C)
#define D3D_SDK_VERSION      32

/* --- minimal D3D9 enums used by core path --- */
typedef enum {
    D3DDEVTYPE_HAL = 1, D3DDEVTYPE_NULLREF = 2, D3DDEVTYPE_REF = 3, D3DDEVTYPE_SW = 4
} D3DDEVTYPE;
typedef enum {
    D3DPRIMITIVETYPE_POINTLIST = 1, D3DPRIMITIVETYPE_LINELIST = 2,
    D3DPRIMITIVETYPE_LINESTRIP = 3, D3DPRIMITIVETYPE_TRIANGLELIST = 4,
    D3DPRIMITIVETYPE_TRIANGLESTRIP = 5, D3DPRIMITIVETYPE_TRIANGLEFAN = 6
} D3DPRIMITIVETYPE;
typedef enum {
    D3DRS_ZENABLE = 7, D3DRS_FILLMODE = 8, D3DRS_SHADEMODE = 9,
    D3DRS_ZWRITEENABLE = 14, D3DRS_ALPHATESTENABLE = 15,
    D3DRS_SRCBLEND = 19, D3DRS_DESTBLEND = 20, D3DRS_CULLMODE = 22,
    D3DRS_ZFUNC = 23, D3DRS_ALPHABLENDENABLE = 27,
    D3DRS_BLENDOP = 171, D3DRS_SCISSORTESTENABLE = 174,
    D3DRS_COLORWRITEENABLE = 168
} D3DRENDERSTATETYPE;
typedef enum {
    D3DTS_VIEW = 2, D3DTS_PROJECTION = 3, D3DTS_WORLD = 256
} D3DTRANSFORMSTATETYPE;

typedef struct {
    float m[4][4];
} D3DMATRIX;

typedef struct { DWORD Format; DWORD Type; DWORD Usage; DWORD Pool; } D3DSURFACE_DESC;
typedef struct { DWORD Width, Height, Depth; DWORD Usage; DWORD Format; DWORD Pool; DWORD MultiSampleType; DWORD MultiSampleQuality; } D3DPRESENT_PARAMETERS;

/* ------------------------------------------------------------------ */
/* Forward declarations                                               */
/* ------------------------------------------------------------------ */
typedef struct IDirect3DDevice9 IDirect3DDevice9;
typedef struct IDirect3D9       IDirect3D9;
typedef struct IDirect3DTexture9 IDirect3DTexture9;

/* --- IUnknown-ish refcount base --- */
typedef struct {
    void **lpVtbl;
    DWORD  refcount;
} ComBase;

/* ================================================================== */
/* IDirect3D9                                                         */
/* ================================================================== */
struct IDirect3D9 {
    void **lpVtbl;
    DWORD  refcount;
    int    adapter_count;
};

/* ================================================================== */
/* IDirect3DDevice9                                                   */
/* ================================================================== */
struct IDirect3DDevice9 {
    void **lpVtbl;
    DWORD  refcount;
    SDL_Window   *window;
    SDL_GLContext glctx;
    int           width, height;
    int           in_scene;
    D3DMATRIX     world, view, proj;
    /* state cache */
    int           rs_z_enable, rs_z_write, rs_alpha_blend, rs_cull;
    unsigned int  rs_src_blend, rs_dest_blend;
    /* bound textures */
    IDirect3DTexture9 *textures[16];
};

/* ================================================================== */
/* IDirect3DTexture9                                                  */
/* ================================================================== */
struct IDirect3DTexture9 {
    void **lpVtbl;
    DWORD  refcount;
    IDirect3DDevice9 *device;
    GLuint gl_tex;
    DWORD  width, height, levels;
};

/* -------------------- helpers -------------------- */
static IDirect3DDevice9 *g_device = NULL;

static GLenum blend_to_gl(unsigned int d3db) {
    switch (d3db) {
        case 1: return GL_ZERO;            /* D3DBLEND_ZERO */
        case 2: return GL_ONE;             /* D3DBLEND_ONE */
        case 3: return GL_SRC_COLOR;       /* SRCCOLOR */
        case 4: return GL_ONE_MINUS_SRC_COLOR;
        case 5: return GL_SRC_ALPHA;
        case 6: return GL_ONE_MINUS_SRC_ALPHA;
        case 7: return GL_DST_ALPHA;
        case 8: return GL_ONE_MINUS_DST_ALPHA;
        case 9: return GL_DST_COLOR;
        case 10:return GL_ONE_MINUS_DST_COLOR;
        default:return GL_ONE;
    }
}

/* ================================================================== */
/* IDirect3D9 methods                                                 */
/* ================================================================== */
static HRESULT __attribute__((unused)) d3d9_QueryInterface(IDirect3D9 *t, const void *riid, void **ppv) { if (ppv) *ppv = t; return D3D_OK; }
static DWORD   d3d9_AddRef(IDirect3D9 *t) { return ++t->refcount; }
static DWORD   d3d9_Release(IDirect3D9 *t) { if (--t->refcount == 0) free(t); return t->refcount; }
static HRESULT d3d9_RegisterSoftwareDevice(IDirect3D9 *t, void *p) { (void)t;(void)p; return D3D_OK; }
static unsigned int d3d9_GetAdapterCount(IDirect3D9 *t) { return (unsigned)t->adapter_count; }
static HRESULT d3d9_GetAdapterIdentifier(IDirect3D9 *t, unsigned int a, DWORD f, void *d) { (void)t;(void)a;(void)f;(void)d; return D3D_OK; }
static unsigned int d3d9_GetAdapterModeCount(IDirect3D9 *t, unsigned int a, DWORD fmt) { (void)t;(void)a;(void)fmt; return 1; }
static HRESULT d3d9_EnumAdapterModes(IDirect3D9 *t, unsigned int a, DWORD fmt, unsigned int m, D3DDISPLAYMODE *mode) {
    (void)t;(void)a;(void)fmt;(void)m; if (!mode) return D3DERR_INVALIDCALL;
    mode->dwWidth=1280; mode->dwHeight=720; mode->fRefreshRate=60.0f; mode->Format=22; return D3D_OK; }
static HRESULT d3d9_GetAdapterDisplayMode(IDirect3D9 *t, unsigned int a, D3DDISPLAYMODE *mode) {
    (void)t;(void)a; if (!mode) return D3DERR_INVALIDCALL;
    mode->dwWidth=1280; mode->dwHeight=720; mode->fRefreshRate=60.0f; mode->Format=22; return D3D_OK; }
static HRESULT d3d9_CheckDeviceType(IDirect3D9 *t, unsigned int a, D3DDEVTYPE dt, DWORD df, DWORD bf, BOOL w) { (void)t;(void)a;(void)dt;(void)df;(void)bf;(void)w; return D3D_OK; }
static HRESULT d3d9_CheckDeviceFormat(IDirect3D9 *t, unsigned int a, D3DDEVTYPE dt, DWORD af, DWORD u, DWORD rf, DWORD cf) { (void)t;(void)a;(void)dt;(void)af;(void)u;(void)rf;(void)cf; return D3D_OK; }
static HRESULT d3d9_CheckDeviceMultiSampleType(IDirect3D9 *t, unsigned int a, D3DDEVTYPE dt, DWORD sf, BOOL w, DWORD mc, DWORD *q) { (void)t;(void)a;(void)dt;(void)sf;(void)w;(void)mc; if(q)*q=0; return D3D_OK; }
static HRESULT d3d9_CheckDepthStencilMatch(IDirect3D9 *t, unsigned int a, D3DDEVTYPE dt, DWORD af, DWORD rf, DWORD df) { (void)t;(void)a;(void)dt;(void)af;(void)rf;(void)df; return D3D_OK; }
static HRESULT d3d9_CheckDeviceFormatConversion(IDirect3D9 *t, unsigned int a, D3DDEVTYPE dt, DWORD sf, DWORD tf) { (void)t;(void)a;(void)dt;(void)sf;(void)tf; return D3D_OK; }
static HRESULT d3d9_GetDeviceCaps(IDirect3D9 *t, unsigned int a, D3DDEVTYPE dt, void *caps) { (void)t;(void)a;(void)dt; if(caps) memset(caps,0,0x100); return D3D_OK; }
static void*   d3d9_GetAdapterMonitor(IDirect3D9 *t, unsigned int a) { (void)t;(void)a; return NULL; }

static HRESULT d3d9_CreateDevice(IDirect3D9 *t, unsigned int adapter, D3DDEVTYPE devtype,
                                 HWND hFocus, DWORD flags, D3DPRESENT_PARAMETERS *pp,
                                 IDirect3DDevice9 **ppDevice);
static void **d3d9_vtbl(void);

static IDirect3D9 *d3d9_new(void) {
    IDirect3D9 *o = calloc(1, sizeof(*o));
    o->lpVtbl = d3d9_vtbl();
    o->refcount = 1;
    o->adapter_count = 1;
    return o;
}

/* ================================================================== */
/* IDirect3DDevice9 methods                                           */
/* ================================================================== */
static HRESULT dev_QueryInterface(IDirect3DDevice9 *t, const void *riid, void **ppv) { (void)riid; if(ppv)*ppv=t; return D3D_OK; }
static DWORD   dev_AddRef(IDirect3DDevice9 *t) { return ++t->refcount; }
static DWORD   dev_Release(IDirect3DDevice9 *t) {
    if (--t->refcount == 0) {
        if (t->glctx) SDL_GL_DeleteContext(t->glctx);
        if (t->window) SDL_DestroyWindow(t->window);
        if (g_device == t) g_device = NULL;
        free(t);
    }
    return t->refcount;
}
static HRESULT dev_TestCooperativeLevel(IDirect3DDevice9 *t) { (void)t; return D3D_OK; }
static unsigned int dev_GetAvailableTextureMem(IDirect3DDevice9 *t) { (void)t; return 256u*1024u*1024u; }
static HRESULT dev_EvictManagedResources(IDirect3DDevice9 *t) { (void)t; return D3D_OK; }
static HRESULT dev_GetDirect3D(IDirect3DDevice9 *t, IDirect3D9 **p) { (void)t; if(p)*p=NULL; return D3D_OK; }
static HRESULT dev_GetDeviceCaps(IDirect3DDevice9 *t, void *caps) { (void)t; if(caps)memset(caps,0,0x100); return D3D_OK; }
static HRESULT dev_GetDisplayMode(IDirect3DDevice9 *t, unsigned int i, D3DDISPLAYMODE *m) { (void)t;(void)i; if(m){m->dwWidth=t->width;m->dwHeight=t->height;m->fRefreshRate=60.0f;m->Format=22;} return D3D_OK; }
static HRESULT dev_GetCreationParameters(IDirect3DDevice9 *t, void *p) { (void)t;(void)p; return D3D_OK; }
static HRESULT dev_SetCursorProperties(IDirect3DDevice9 *t, unsigned int x, unsigned int y, void *s) { (void)t;(void)x;(void)y;(void)s; return D3D_OK; }
static void    dev_SetCursorPosition(IDirect3DDevice9 *t, int x, int y, DWORD f) { (void)t;(void)x;(void)y;(void)f; }
static BOOL    dev_ShowCursor(IDirect3DDevice9 *t, BOOL b) { (void)t;(void)b; return TRUE; }
static HRESULT dev_CreateAdditionalSwapChain(IDirect3DDevice9 *t, D3DPRESENT_PARAMETERS *p, void **s) { (void)t;(void)p; if(s)*s=NULL; return D3D_OK; }
static HRESULT dev_GetSwapChain(IDirect3DDevice9 *t, unsigned int i, void **s) { (void)t;(void)i; if(s)*s=NULL; return D3D_OK; }
static unsigned int dev_GetNumberOfSwapChains(IDirect3DDevice9 *t) { (void)t; return 1; }
static HRESULT dev_Reset(IDirect3DDevice9 *t, D3DPRESENT_PARAMETERS *p) { (void)t;(void)p; return D3D_OK; }
static HRESULT dev_Present(IDirect3DDevice9 *t, const RECT *s, const RECT *d, HWND w, const void *r) {
    (void)s;(void)d;(void)w;(void)r;
    if (t && t->window) SDL_GL_SwapWindow(t->window);
    return D3D_OK;
}
static HRESULT dev_GetBackBuffer(IDirect3DDevice9 *t, unsigned int s, unsigned int b, DWORD type, void **bb) { (void)t;(void)s;(void)b;(void)type; if(bb)*bb=NULL; return D3D_OK; }
static HRESULT dev_GetRasterStatus(IDirect3DDevice9 *t, unsigned int s, void *rs) { (void)t;(void)s;(void)rs; return D3D_OK; }
static HRESULT dev_SetDialogBoxMode(IDirect3DDevice9 *t, BOOL b) { (void)t;(void)b; return D3D_OK; }
static void    dev_SetGammaRamp(IDirect3DDevice9 *t, unsigned int i, DWORD f, const void *r) { (void)t;(void)i;(void)f;(void)r; }
static void    dev_GetGammaRamp(IDirect3DDevice9 *t, unsigned int i, void *r) { (void)t;(void)i;(void)r; }

static HRESULT dev_CreateTexture(IDirect3DDevice9 *t, unsigned int w, unsigned int h, unsigned int levels,
                                 DWORD usage, DWORD fmt, DWORD pool, IDirect3DTexture9 **out);
static HRESULT dev_CreateVolumeTexture(IDirect3DDevice9 *t, unsigned int w, unsigned int h, unsigned int d, unsigned int l, DWORD u, DWORD f, DWORD p, void **o){ (void)t;(void)w;(void)h;(void)d;(void)l;(void)u;(void)f;(void)p; if(o)*o=NULL; return D3D_OK; }
static HRESULT dev_CreateCubeTexture(IDirect3DDevice9 *t, unsigned int e, unsigned int l, DWORD u, DWORD f, DWORD p, void **o){ (void)t;(void)e;(void)l;(void)u;(void)f;(void)p; if(o)*o=NULL; return D3D_OK; }
static HRESULT dev_CreateVertexBuffer(IDirect3DDevice9 *t, unsigned int len, DWORD u, DWORD fvf, DWORD p, void **o){ (void)t;(void)len;(void)u;(void)fvf;(void)p; if(o)*o=NULL; return D3D_OK; }
static HRESULT dev_CreateIndexBuffer(IDirect3DDevice9 *t, unsigned int len, DWORD u, DWORD f, DWORD p, void **o){ (void)t;(void)len;(void)u;(void)f;(void)p; if(o)*o=NULL; return D3D_OK; }
static HRESULT dev_CreateRenderTarget(IDirect3DDevice9 *t, unsigned int w, unsigned int h, DWORD f, DWORD ms, DWORD mq, BOOL l, void **o){ (void)t;(void)w;(void)h;(void)f;(void)ms;(void)mq;(void)l; if(o)*o=NULL; return D3D_OK; }
static HRESULT dev_CreateDepthStencilSurface(IDirect3DDevice9 *t, unsigned int w, unsigned int h, DWORD f, DWORD ms, DWORD mq, BOOL l, void **o){ (void)t;(void)w;(void)h;(void)f;(void)ms;(void)mq;(void)l; if(o)*o=NULL; return D3D_OK; }
static HRESULT dev_UpdateSurface(IDirect3DDevice9 *t, void *a, const RECT *r, void *b, const void *p){ (void)t;(void)a;(void)r;(void)b;(void)p; return D3D_OK; }
static HRESULT dev_UpdateTexture(IDirect3DDevice9 *t, void *a, void *b){ (void)t;(void)a;(void)b; return D3D_OK; }
static HRESULT dev_GetRenderTargetData(IDirect3DDevice9 *t, void *a, void *b){ (void)t;(void)a;(void)b; return D3D_OK; }
static HRESULT dev_GetFrontBufferData(IDirect3DDevice9 *t, unsigned int s, void *d){ (void)t;(void)s;(void)d; return D3D_OK; }
static HRESULT dev_StretchRect(IDirect3DDevice9 *t, void *a, const RECT *b, void *c, const RECT *d, DWORD e){ (void)t;(void)a;(void)b;(void)c;(void)d;(void)e; return D3D_OK; }
static HRESULT dev_ColorFill(IDirect3DDevice9 *t, void *a, const RECT *b, D3DCOLOR c){ (void)t;(void)a;(void)b;(void)c; return D3D_OK; }
static HRESULT dev_CreateOffscreenPlainSurface(IDirect3DDevice9 *t, unsigned int w, unsigned int h, DWORD f, DWORD p, void **o){ (void)t;(void)w;(void)h;(void)f;(void)p; if(o)*o=NULL; return D3D_OK; }
static HRESULT dev_SetRenderTarget(IDirect3DDevice9 *t, unsigned int i, void *s){ (void)t;(void)i;(void)s; return D3D_OK; }
static HRESULT dev_GetRenderTarget(IDirect3DDevice9 *t, unsigned int i, void **s){ (void)t;(void)i; if(s)*s=NULL; return D3D_OK; }
static HRESULT dev_SetDepthStencilSurface(IDirect3DDevice9 *t, void *s){ (void)t;(void)s; return D3D_OK; }
static HRESULT dev_GetDepthStencilSurface(IDirect3DDevice9 *t, void **s){ (void)t; if(s)*s=NULL; return D3D_OK; }
static HRESULT dev_BeginScene(IDirect3DDevice9 *t) { if(t)t->in_scene=1; return D3D_OK; }
static HRESULT dev_EndScene(IDirect3DDevice9 *t) { if(t)t->in_scene=0; return D3D_OK; }
static HRESULT dev_Clear(IDirect3DDevice9 *t, DWORD flags, const void *rects, DWORD n, D3DCOLOR color, float z, DWORD stencil) {
    (void)rects;(void)n;(void)stencil;
    if (!t) return D3DERR_INVALIDCALL;
    glClearColor(((color>>16)&0xff)/255.0f, ((color>>8)&0xff)/255.0f, (color&0xff)/255.0f, ((color>>24)&0xff)/255.0f);
    GLbitfield bits = 0;
    if (flags & 0x1) bits |= GL_COLOR_BUFFER_BIT;      /* D3DCLEAR_TARGET */
    if (flags & 0x2) { bits |= GL_DEPTH_BUFFER_BIT; glClearDepth(z); }
    if (flags & 0x4) bits |= GL_STENCIL_BUFFER_BIT;
    glClear(bits);
    return D3D_OK;
}
static HRESULT dev_SetTransform(IDirect3DDevice9 *t, DWORD state, const D3DMATRIX *m) {
    if(!t||!m) return D3DERR_INVALIDCALL;
    if (state == D3DTS_WORLD) t->world = *m;
    else if (state == D3DTS_VIEW) t->view = *m;
    else if (state == D3DTS_PROJECTION) t->proj = *m;
    return D3D_OK;
}
static HRESULT dev_GetTransform(IDirect3DDevice9 *t, DWORD state, D3DMATRIX *m) {
    if(!t||!m) return D3DERR_INVALIDCALL;
    if (state == D3DTS_WORLD) *m = t->world;
    else if (state == D3DTS_VIEW) *m = t->view;
    else if (state == D3DTS_PROJECTION) *m = t->proj;
    else memset(m,0,sizeof(*m));
    return D3D_OK;
}
static HRESULT dev_MultiplyTransform(IDirect3DDevice9 *t, DWORD state, const D3DMATRIX *m) { (void)t;(void)state;(void)m; return D3D_OK; }
static HRESULT dev_SetViewport(IDirect3DDevice9 *t, const void *vp) { (void)t;(void)vp; return D3D_OK; }
static HRESULT dev_GetViewport(IDirect3DDevice9 *t, void *vp) { (void)t;(void)vp; return D3D_OK; }
static HRESULT dev_SetMaterial(IDirect3DDevice9 *t, const void *m) { (void)t;(void)m; return D3D_OK; }
static HRESULT dev_GetMaterial(IDirect3DDevice9 *t, void *m) { (void)t;(void)m; return D3D_OK; }
static HRESULT dev_SetLight(IDirect3DDevice9 *t, DWORD i, const void *l) { (void)t;(void)i;(void)l; return D3D_OK; }
static HRESULT dev_GetLight(IDirect3DDevice9 *t, DWORD i, void *l) { (void)t;(void)i;(void)l; return D3D_OK; }
static HRESULT dev_LightEnable(IDirect3DDevice9 *t, DWORD i, BOOL e) { (void)t;(void)i;(void)e; return D3D_OK; }
static HRESULT dev_GetLightEnable(IDirect3DDevice9 *t, DWORD i, BOOL *e) { (void)t;(void)i; if(e)*e=FALSE; return D3D_OK; }
static HRESULT dev_SetClipPlane(IDirect3DDevice9 *t, DWORD i, const float *p) { (void)t;(void)i;(void)p; return D3D_OK; }
static HRESULT dev_GetClipPlane(IDirect3DDevice9 *t, DWORD i, float *p) { (void)t;(void)i;(void)p; return D3D_OK; }
static HRESULT dev_SetRenderState(IDirect3DDevice9 *t, DWORD state, DWORD value) {
    if(!t) return D3DERR_INVALIDCALL;
    switch (state) {
        case D3DRS_ZENABLE: t->rs_z_enable = (int)value; if(value){glEnable(GL_DEPTH_TEST);}else{glDisable(GL_DEPTH_TEST);} break;
        case D3DRS_ZWRITEENABLE: t->rs_z_write = (int)value; glDepthMask(value?GL_TRUE:GL_FALSE); break;
        case D3DRS_ALPHABLENDENABLE: t->rs_alpha_blend = (int)value; if(value){glEnable(GL_BLEND);}else{glDisable(GL_BLEND);} break;
        case D3DRS_SRCBLEND: t->rs_src_blend = value; glBlendFunc(blend_to_gl(value), blend_to_gl(t->rs_dest_blend)); break;
        case D3DRS_DESTBLEND: t->rs_dest_blend = value; glBlendFunc(blend_to_gl(t->rs_src_blend), blend_to_gl(value)); break;
        case D3DRS_CULLMODE: t->rs_cull = (int)value; if(value==1){glEnable(GL_CULL_FACE);glCullFace(GL_BACK);}else if(value==2){glEnable(GL_CULL_FACE);glCullFace(GL_FRONT);}else{glDisable(GL_CULL_FACE);} break;
        default: break;
    }
    return D3D_OK;
}
static HRESULT dev_GetRenderState(IDirect3DDevice9 *t, DWORD state, DWORD *value) {
    if(!t||!value) return D3DERR_INVALIDCALL;
    switch(state){case D3DRS_ZENABLE:*value=t->rs_z_enable;break;case D3DRS_ZWRITEENABLE:*value=t->rs_z_write;break;case D3DRS_ALPHABLENDENABLE:*value=t->rs_alpha_blend;break;default:*value=0;break;}
    return D3D_OK;
}
static HRESULT dev_CreateStateBlock(IDirect3DDevice9 *t, DWORD type, void **sb){ (void)t;(void)type; if(sb)*sb=NULL; return D3D_OK; }
static HRESULT dev_BeginStateBlock(IDirect3DDevice9 *t){ (void)t; return D3D_OK; }
static HRESULT dev_EndStateBlock(IDirect3DDevice9 *t, void **sb){ (void)t; if(sb)*sb=NULL; return D3D_OK; }
static HRESULT dev_SetClipStatus(IDirect3DDevice9 *t, const void *cs){ (void)t;(void)cs; return D3D_OK; }
static HRESULT dev_GetClipStatus(IDirect3DDevice9 *t, void *cs){ (void)t;(void)cs; return D3D_OK; }
static HRESULT dev_GetTexture(IDirect3DDevice9 *t, DWORD stage, IDirect3DTexture9 **tex){ if(!t||!tex) return D3DERR_INVALIDCALL; *tex = (stage<16)?t->textures[stage]:NULL; return D3D_OK; }
static HRESULT dev_SetTexture(IDirect3DDevice9 *t, DWORD stage, IDirect3DTexture9 *tex) {
    if(!t) return D3DERR_INVALIDCALL;
    if(stage<16) t->textures[stage]=tex;
    glActiveTexture(GL_TEXTURE0 + (stage<16?stage:0));
    if(tex) glBindTexture(GL_TEXTURE_2D, tex->gl_tex); else glBindTexture(GL_TEXTURE_2D, 0);
    return D3D_OK;
}
static HRESULT dev_GetTextureStageState(IDirect3DDevice9 *t, DWORD s, DWORD type, DWORD *v){ (void)t;(void)s;(void)type; if(v)*v=0; return D3D_OK; }
static HRESULT dev_SetTextureStageState(IDirect3DDevice9 *t, DWORD s, DWORD type, DWORD v){ (void)t;(void)s;(void)type;(void)v; return D3D_OK; }
static HRESULT dev_GetSamplerState(IDirect3DDevice9 *t, DWORD s, DWORD type, DWORD *v){ (void)t;(void)s;(void)type; if(v)*v=0; return D3D_OK; }
static HRESULT dev_SetSamplerState(IDirect3DDevice9 *t, DWORD s, DWORD type, DWORD v){ (void)t;(void)s;(void)type;(void)v; return D3D_OK; }
static HRESULT dev_ValidateDevice(IDirect3DDevice9 *t, DWORD *passes){ (void)t; if(passes)*passes=1; return D3D_OK; }
static HRESULT dev_SetPaletteEntries(IDirect3DDevice9 *t, DWORD p, const void *e){ (void)t;(void)p;(void)e; return D3D_OK; }
static HRESULT dev_GetPaletteEntries(IDirect3DDevice9 *t, DWORD p, void *e){ (void)t;(void)p;(void)e; return D3D_OK; }
static HRESULT dev_SetCurrentTexturePalette(IDirect3DDevice9 *t, DWORD p){ (void)t;(void)p; return D3D_OK; }
static HRESULT dev_GetCurrentTexturePalette(IDirect3DDevice9 *t, DWORD *p){ (void)t; if(p)*p=0; return D3D_OK; }
static HRESULT dev_SetScissorRect(IDirect3DDevice9 *t, const RECT *r){ (void)t;(void)r; return D3D_OK; }
static HRESULT dev_GetScissorRect(IDirect3DDevice9 *t, RECT *r){ (void)t;(void)r; return D3D_OK; }
static HRESULT dev_SetSoftwareVertexProcessing(IDirect3DDevice9 *t, BOOL b){ (void)t;(void)b; return D3D_OK; }
static BOOL    dev_GetSoftwareVertexProcessing(IDirect3DDevice9 *t){ (void)t; return FALSE; }
static HRESULT dev_SetNPatchMode(IDirect3DDevice9 *t, float n){ (void)t;(void)n; return D3D_OK; }
static float   dev_GetNPatchMode(IDirect3DDevice9 *t){ (void)t; return 0.0f; }
static HRESULT dev_DrawPrimitive(IDirect3DDevice9 *t, D3DPRIMITIVETYPE pt, unsigned int start, unsigned int count) {
    if(!t) return D3DERR_INVALIDCALL;
    GLenum m = GL_TRIANGLES;
    switch(pt){case D3DPRIMITIVETYPE_POINTLIST:m=GL_POINTS;break;case D3DPRIMITIVETYPE_LINELIST:m=GL_LINES;break;case D3DPRIMITIVETYPE_LINESTRIP:m=GL_LINE_STRIP;break;case D3DPRIMITIVETYPE_TRIANGLELIST:m=GL_TRIANGLES;break;case D3DPRIMITIVETYPE_TRIANGLESTRIP:m=GL_TRIANGLE_STRIP;break;case D3DPRIMITIVETYPE_TRIANGLEFAN:m=GL_TRIANGLE_FAN;break;default:break;}
    glDrawArrays(m, (GLint)start, (GLsizei)count);
    return D3D_OK;
}
static HRESULT dev_DrawIndexedPrimitive(IDirect3DDevice9 *t, D3DPRIMITIVETYPE pt, int base, unsigned int min, unsigned int num, unsigned int start, unsigned int count) { (void)t;(void)pt;(void)base;(void)min;(void)num;(void)start;(void)count; return D3D_OK; }
static HRESULT dev_DrawPrimitiveUP(IDirect3DDevice9 *t, D3DPRIMITIVETYPE pt, unsigned int count, const void *data, unsigned int stride) {
    if(!t||!data) return D3DERR_INVALIDCALL;
    GLenum m = GL_TRIANGLES;
    switch(pt){case D3DPRIMITIVETYPE_POINTLIST:m=GL_POINTS;break;case D3DPRIMITIVETYPE_LINELIST:m=GL_LINES;break;case D3DPRIMITIVETYPE_LINESTRIP:m=GL_LINE_STRIP;break;case D3DPRIMITIVETYPE_TRIANGLELIST:m=GL_TRIANGLES;break;case D3DPRIMITIVETYPE_TRIANGLESTRIP:m=GL_TRIANGLE_STRIP;break;case D3DPRIMITIVETYPE_TRIANGLEFAN:m=GL_TRIANGLE_FAN;break;default:break;}
    glInterleavedArrays(GL_T2F_C4F_N3F_V3F, (GLsizei)stride, data);
    glDrawArrays(m, 0, (GLsizei)count);
    return D3D_OK;
}
static HRESULT dev_DrawIndexedPrimitiveUP(IDirect3DDevice9 *t, D3DPRIMITIVETYPE pt, unsigned int minv, unsigned int numv, unsigned int count, const void *idx, DWORD fmt, const void *vtx, unsigned int stride) { (void)t;(void)pt;(void)minv;(void)numv;(void)count;(void)idx;(void)fmt;(void)vtx;(void)stride; return D3D_OK; }
static HRESULT dev_ProcessVertices(IDirect3DDevice9 *t, unsigned int a, unsigned int b, unsigned int c, void *d, void *e, DWORD f){ (void)t;(void)a;(void)b;(void)c;(void)d;(void)e;(void)f; return D3D_OK; }
static HRESULT dev_CreateVertexDeclaration(IDirect3DDevice9 *t, const void *d, void **o){ (void)t;(void)d; if(o)*o=NULL; return D3D_OK; }
static HRESULT dev_SetVertexDeclaration(IDirect3DDevice9 *t, void *d){ (void)t;(void)d; return D3D_OK; }
static HRESULT dev_GetVertexDeclaration(IDirect3DDevice9 *t, void **d){ (void)t; if(d)*d=NULL; return D3D_OK; }
static HRESULT dev_SetFVF(IDirect3DDevice9 *t, DWORD fvf){ (void)t;(void)fvf; return D3D_OK; }
static HRESULT dev_GetFVF(IDirect3DDevice9 *t, DWORD *fvf){ (void)t; if(fvf)*fvf=0; return D3D_OK; }
static HRESULT dev_CreateVertexShader(IDirect3DDevice9 *t, const DWORD *f, void **o){ (void)t;(void)f; if(o)*o=NULL; return D3D_OK; }
static HRESULT dev_SetVertexShader(IDirect3DDevice9 *t, void *s){ (void)t;(void)s; return D3D_OK; }
static HRESULT dev_GetVertexShader(IDirect3DDevice9 *t, void **s){ (void)t; if(s)*s=NULL; return D3D_OK; }
static HRESULT dev_SetVertexShaderConstantF(IDirect3DDevice9 *t, unsigned int s, const float *d, unsigned int n){ (void)t;(void)s;(void)d;(void)n; return D3D_OK; }
static HRESULT dev_GetVertexShaderConstantF(IDirect3DDevice9 *t, unsigned int s, float *d, unsigned int n){ (void)t;(void)s;(void)d;(void)n; return D3D_OK; }
static HRESULT dev_SetVertexShaderConstantI(IDirect3DDevice9 *t, unsigned int s, const int *d, unsigned int n){ (void)t;(void)s;(void)d;(void)n; return D3D_OK; }
static HRESULT dev_GetVertexShaderConstantI(IDirect3DDevice9 *t, unsigned int s, int *d, unsigned int n){ (void)t;(void)s;(void)d;(void)n; return D3D_OK; }
static HRESULT dev_SetVertexShaderConstantB(IDirect3DDevice9 *t, unsigned int s, const BOOL *d, unsigned int n){ (void)t;(void)s;(void)d;(void)n; return D3D_OK; }
static HRESULT dev_GetVertexShaderConstantB(IDirect3DDevice9 *t, unsigned int s, BOOL *d, unsigned int n){ (void)t;(void)s;(void)d;(void)n; return D3D_OK; }
static HRESULT dev_SetStreamSource(IDirect3DDevice9 *t, unsigned int s, void *v, unsigned int off, unsigned int stride){ (void)t;(void)s;(void)v;(void)off;(void)stride; return D3D_OK; }
static HRESULT dev_GetStreamSource(IDirect3DDevice9 *t, unsigned int s, void **v, unsigned int *off, unsigned int *stride){ (void)t;(void)s; if(v)*v=NULL; if(off)*off=0; if(stride)*stride=0; return D3D_OK; }
static HRESULT dev_SetStreamSourceFreq(IDirect3DDevice9 *t, unsigned int s, unsigned int f){ (void)t;(void)s;(void)f; return D3D_OK; }
static HRESULT dev_GetStreamSourceFreq(IDirect3DDevice9 *t, unsigned int s, unsigned int *f){ (void)t;(void)s; if(f)*f=1; return D3D_OK; }
static HRESULT dev_SetIndices(IDirect3DDevice9 *t, void *i){ (void)t;(void)i; return D3D_OK; }
static HRESULT dev_GetIndices(IDirect3DDevice9 *t, void **i){ (void)t; if(i)*i=NULL; return D3D_OK; }
static HRESULT dev_CreatePixelShader(IDirect3DDevice9 *t, const DWORD *f, void **o){ (void)t;(void)f; if(o)*o=NULL; return D3D_OK; }
static HRESULT dev_SetPixelShader(IDirect3DDevice9 *t, void *s){ (void)t;(void)s; return D3D_OK; }
static HRESULT dev_GetPixelShader(IDirect3DDevice9 *t, void **s){ (void)t; if(s)*s=NULL; return D3D_OK; }
static HRESULT dev_SetPixelShaderConstantF(IDirect3DDevice9 *t, unsigned int s, const float *d, unsigned int n){ (void)t;(void)s;(void)d;(void)n; return D3D_OK; }
static HRESULT dev_GetPixelShaderConstantF(IDirect3DDevice9 *t, unsigned int s, float *d, unsigned int n){ (void)t;(void)s;(void)d;(void)n; return D3D_OK; }
static HRESULT dev_SetPixelShaderConstantI(IDirect3DDevice9 *t, unsigned int s, const int *d, unsigned int n){ (void)t;(void)s;(void)d;(void)n; return D3D_OK; }
static HRESULT dev_GetPixelShaderConstantI(IDirect3DDevice9 *t, unsigned int s, int *d, unsigned int n){ (void)t;(void)s;(void)d;(void)n; return D3D_OK; }
static HRESULT dev_SetPixelShaderConstantB(IDirect3DDevice9 *t, unsigned int s, const BOOL *d, unsigned int n){ (void)t;(void)s;(void)d;(void)n; return D3D_OK; }
static HRESULT dev_GetPixelShaderConstantB(IDirect3DDevice9 *t, unsigned int s, BOOL *d, unsigned int n){ (void)t;(void)s;(void)d;(void)n; return D3D_OK; }
static HRESULT dev_DrawRectPatch(IDirect3DDevice9 *t, unsigned int h, const float *n, const void *i){ (void)t;(void)h;(void)n;(void)i; return D3D_OK; }
static HRESULT dev_DrawTriPatch(IDirect3DDevice9 *t, unsigned int h, const float *n, const void *i){ (void)t;(void)h;(void)n;(void)i; return D3D_OK; }
static HRESULT dev_DeletePatch(IDirect3DDevice9 *t, unsigned int h){ (void)t;(void)h; return D3D_OK; }
static HRESULT dev_CreateQuery(IDirect3DDevice9 *t, DWORD type, void **q){ (void)t;(void)type; if(q)*q=NULL; return D3D_OK; }

static void **d3d9_device_vtbl(void);

/* ================================================================== */
/* IDirect3DTexture9 methods                                          */
/* ================================================================== */
static HRESULT tex_QueryInterface(IDirect3DTexture9 *t, const void *riid, void **ppv){ (void)riid; if(ppv)*ppv=t; return D3D_OK; }
static DWORD   tex_AddRef(IDirect3DTexture9 *t){ return ++t->refcount; }
static DWORD   tex_Release(IDirect3DTexture9 *t){
    if(--t->refcount==0){ if(t->gl_tex) glDeleteTextures(1,&t->gl_tex); free(t); return 0; } return t->refcount;
}
static HRESULT tex_GetDevice(IDirect3DTexture9 *t, IDirect3DDevice9 **d){ if(d)*d=t->device; return D3D_OK; }
static HRESULT tex_SetPrivateData(IDirect3DTexture9 *t, const void *g, const void *d, DWORD s, DWORD f){ (void)t;(void)g;(void)d;(void)s;(void)f; return D3D_OK; }
static HRESULT tex_GetPrivateData(IDirect3DTexture9 *t, const void *g, void *d, DWORD *s){ (void)t;(void)g;(void)d; if(s)*s=0; return D3D_OK; }
static HRESULT tex_FreePrivateData(IDirect3DTexture9 *t, const void *g){ (void)t;(void)g; return D3D_OK; }
static DWORD   tex_SetPriority(IDirect3DTexture9 *t, DWORD p){ (void)t;(void)p; return 0; }
static DWORD   tex_GetPriority(IDirect3DTexture9 *t){ (void)t; return 0; }
static void    tex_PreLoad(IDirect3DTexture9 *t){ (void)t; }
static DWORD   tex_GetType(IDirect3DTexture9 *t){ (void)t; return 3; /* D3DRTYPE_TEXTURE */ }
static DWORD   tex_SetLOD(IDirect3DTexture9 *t, DWORD l){ (void)t;(void)l; return 0; }
static DWORD   tex_GetLOD(IDirect3DTexture9 *t){ (void)t; return 0; }
static DWORD   tex_GetLevelCount(IDirect3DTexture9 *t){ return t->levels; }
static HRESULT tex_SetAutoGenFilterType(IDirect3DTexture9 *t, DWORD f){ (void)t;(void)f; return D3D_OK; }
static DWORD   tex_GetAutoGenFilterType(IDirect3DTexture9 *t){ (void)t; return 0; }
static void    tex_GenerateMipSubLevels(IDirect3DTexture9 *t){ (void)t; }
static HRESULT tex_GetLevelDesc(IDirect3DTexture9 *t, unsigned int level, D3DSURFACE_DESC *d){
    (void)level; if(!d) return D3DERR_INVALIDCALL;
    d->Format=22; d->Type=3; d->Usage=0; d->Pool=0; return D3D_OK;
}
static HRESULT tex_GetSurfaceLevel(IDirect3DTexture9 *t, unsigned int level, void **s){ (void)t;(void)level; if(s)*s=NULL; return D3D_OK; }
static HRESULT tex_LockRect(IDirect3DTexture9 *t, unsigned int level, void *data, const RECT *r, DWORD flags){ (void)t;(void)level;(void)data;(void)r;(void)flags; return D3D_OK; }
static HRESULT tex_UnlockRect(IDirect3DTexture9 *t, unsigned int level){ (void)t;(void)level; return D3D_OK; }
static HRESULT tex_AddDirtyRect(IDirect3DTexture9 *t, const RECT *r){ (void)t;(void)r; return D3D_OK; }

static void **d3d9_texture_vtbl(void);

/* ---- build the vtables ---- */
static void **d3d9_vtbl(void) {
    static void *v[17];
    if (!v[0]) {
        v[0]=(void*)d3d9_QueryInterface; v[1]=(void*)d3d9_AddRef; v[2]=(void*)d3d9_Release;
        v[3]=(void*)d3d9_RegisterSoftwareDevice; v[4]=(void*)d3d9_GetAdapterCount;
        v[5]=(void*)d3d9_GetAdapterIdentifier; v[6]=(void*)d3d9_GetAdapterModeCount;
        v[7]=(void*)d3d9_EnumAdapterModes; v[8]=(void*)d3d9_GetAdapterDisplayMode;
        v[9]=(void*)d3d9_CheckDeviceType; v[10]=(void*)d3d9_CheckDeviceFormat;
        v[11]=(void*)d3d9_CheckDeviceMultiSampleType; v[12]=(void*)d3d9_CheckDepthStencilMatch;
        v[13]=(void*)d3d9_CheckDeviceFormatConversion; v[14]=(void*)d3d9_GetDeviceCaps;
        v[15]=(void*)d3d9_GetAdapterMonitor; v[16]=(void*)d3d9_CreateDevice;
    }
    return v;
}

static void **d3d9_device_vtbl(void) {
    static void *v[119];
    if (!v[0]) {
        v[0]=(void*)dev_QueryInterface; v[1]=(void*)dev_AddRef; v[2]=(void*)dev_Release;
        v[3]=(void*)dev_TestCooperativeLevel; v[4]=(void*)dev_GetAvailableTextureMem;
        v[5]=(void*)dev_EvictManagedResources; v[6]=(void*)dev_GetDirect3D;
        v[7]=(void*)dev_GetDeviceCaps; v[8]=(void*)dev_GetDisplayMode;
        v[9]=(void*)dev_GetCreationParameters; v[10]=(void*)dev_SetCursorProperties;
        v[11]=(void*)dev_SetCursorPosition; v[12]=(void*)dev_ShowCursor;
        v[13]=(void*)dev_CreateAdditionalSwapChain; v[14]=(void*)dev_GetSwapChain;
        v[15]=(void*)dev_GetNumberOfSwapChains; v[16]=(void*)dev_Reset;
        v[17]=(void*)dev_Present; v[18]=(void*)dev_GetBackBuffer;
        v[19]=(void*)dev_GetRasterStatus; v[20]=(void*)dev_SetDialogBoxMode;
        v[21]=(void*)dev_SetGammaRamp; v[22]=(void*)dev_GetGammaRamp;
        v[23]=(void*)dev_CreateTexture; v[24]=(void*)dev_CreateVolumeTexture;
        v[25]=(void*)dev_CreateCubeTexture; v[26]=(void*)dev_CreateVertexBuffer;
        v[27]=(void*)dev_CreateIndexBuffer; v[28]=(void*)dev_CreateRenderTarget;
        v[29]=(void*)dev_CreateDepthStencilSurface; v[30]=(void*)dev_UpdateSurface;
        v[31]=(void*)dev_UpdateTexture; v[32]=(void*)dev_GetRenderTargetData;
        v[33]=(void*)dev_GetFrontBufferData; v[34]=(void*)dev_StretchRect;
        v[35]=(void*)dev_ColorFill; v[36]=(void*)dev_CreateOffscreenPlainSurface;
        v[37]=(void*)dev_SetRenderTarget; v[38]=(void*)dev_GetRenderTarget;
        v[39]=(void*)dev_SetDepthStencilSurface; v[40]=(void*)dev_GetDepthStencilSurface;
        v[41]=(void*)dev_BeginScene; v[42]=(void*)dev_EndScene;
        v[43]=(void*)dev_Clear; v[44]=(void*)dev_SetTransform;
        v[45]=(void*)dev_GetTransform; v[46]=(void*)dev_MultiplyTransform;
        v[47]=(void*)dev_SetViewport; v[48]=(void*)dev_GetViewport;
        v[49]=(void*)dev_SetMaterial; v[50]=(void*)dev_GetMaterial;
        v[51]=(void*)dev_SetLight; v[52]=(void*)dev_GetLight;
        v[53]=(void*)dev_LightEnable; v[54]=(void*)dev_GetLightEnable;
        v[55]=(void*)dev_SetClipPlane; v[56]=(void*)dev_GetClipPlane;
        v[57]=(void*)dev_SetRenderState; v[58]=(void*)dev_GetRenderState;
        v[59]=(void*)dev_CreateStateBlock; v[60]=(void*)dev_BeginStateBlock;
        v[61]=(void*)dev_EndStateBlock; v[62]=(void*)dev_SetClipStatus;
        v[63]=(void*)dev_GetClipStatus; v[64]=(void*)dev_GetTexture;
        v[65]=(void*)dev_SetTexture; v[66]=(void*)dev_GetTextureStageState;
        v[67]=(void*)dev_SetTextureStageState; v[68]=(void*)dev_GetSamplerState;
        v[69]=(void*)dev_SetSamplerState; v[70]=(void*)dev_ValidateDevice;
        v[71]=(void*)dev_SetPaletteEntries; v[72]=(void*)dev_GetPaletteEntries;
        v[73]=(void*)dev_SetCurrentTexturePalette; v[74]=(void*)dev_GetCurrentTexturePalette;
        v[75]=(void*)dev_SetScissorRect; v[76]=(void*)dev_GetScissorRect;
        v[77]=(void*)dev_SetSoftwareVertexProcessing; v[78]=(void*)dev_GetSoftwareVertexProcessing;
        v[79]=(void*)dev_SetNPatchMode; v[80]=(void*)dev_GetNPatchMode;
        v[81]=(void*)dev_DrawPrimitive; v[82]=(void*)dev_DrawIndexedPrimitive;
        v[83]=(void*)dev_DrawPrimitiveUP; v[84]=(void*)dev_DrawIndexedPrimitiveUP;
        v[85]=(void*)dev_ProcessVertices; v[86]=(void*)dev_CreateVertexDeclaration;
        v[87]=(void*)dev_SetVertexDeclaration; v[88]=(void*)dev_GetVertexDeclaration;
        v[89]=(void*)dev_SetFVF; v[90]=(void*)dev_GetFVF;
        v[91]=(void*)dev_CreateVertexShader; v[92]=(void*)dev_SetVertexShader;
        v[93]=(void*)dev_GetVertexShader; v[94]=(void*)dev_SetVertexShaderConstantF;
        v[95]=(void*)dev_GetVertexShaderConstantF; v[96]=(void*)dev_SetVertexShaderConstantI;
        v[97]=(void*)dev_GetVertexShaderConstantI; v[98]=(void*)dev_SetVertexShaderConstantB;
        v[99]=(void*)dev_GetVertexShaderConstantB; v[100]=(void*)dev_SetStreamSource;
        v[101]=(void*)dev_GetStreamSource; v[102]=(void*)dev_SetStreamSourceFreq;
        v[103]=(void*)dev_GetStreamSourceFreq; v[104]=(void*)dev_SetIndices;
        v[105]=(void*)dev_GetIndices; v[106]=(void*)dev_CreatePixelShader;
        v[107]=(void*)dev_SetPixelShader; v[108]=(void*)dev_GetPixelShader;
        v[109]=(void*)dev_SetPixelShaderConstantF; v[110]=(void*)dev_GetPixelShaderConstantF;
        v[111]=(void*)dev_SetPixelShaderConstantI; v[112]=(void*)dev_GetPixelShaderConstantI;
        v[113]=(void*)dev_SetPixelShaderConstantB; v[114]=(void*)dev_GetPixelShaderConstantB;
        v[115]=(void*)dev_DrawRectPatch; v[116]=(void*)dev_DrawTriPatch;
        v[117]=(void*)dev_DeletePatch; v[118]=(void*)dev_CreateQuery;
    }
    return v;
}

static void **d3d9_texture_vtbl(void) {
    static void *v[22];
    if (!v[0]) {
        v[0]=(void*)tex_QueryInterface; v[1]=(void*)tex_AddRef; v[2]=(void*)tex_Release;
        v[3]=(void*)tex_GetDevice; v[4]=(void*)tex_SetPrivateData;
        v[5]=(void*)tex_GetPrivateData; v[6]=(void*)tex_FreePrivateData;
        v[7]=(void*)tex_SetPriority; v[8]=(void*)tex_GetPriority;
        v[9]=(void*)tex_PreLoad; v[10]=(void*)tex_GetType;
        v[11]=(void*)tex_SetLOD; v[12]=(void*)tex_GetLOD;
        v[13]=(void*)tex_GetLevelCount; v[14]=(void*)tex_SetAutoGenFilterType;
        v[15]=(void*)tex_GetAutoGenFilterType; v[16]=(void*)tex_GenerateMipSubLevels;
        v[17]=(void*)tex_GetLevelDesc; v[18]=(void*)tex_GetSurfaceLevel;
        v[19]=(void*)tex_LockRect; v[20]=(void*)tex_UnlockRect;
        v[21]=(void*)tex_AddDirtyRect;
    }
    return v;
}

/* ================================================================== */
/* IDirect3D9::CreateDevice                                           */
/* ================================================================== */
static HRESULT d3d9_CreateDevice(IDirect3D9 *t, unsigned int adapter, D3DDEVTYPE devtype,
                                 HWND hFocus, DWORD flags, D3DPRESENT_PARAMETERS *pp,
                                 IDirect3DDevice9 **ppDevice) {
    (void)t;(void)adapter;(void)devtype;(void)hFocus;(void)flags;
    if (!ppDevice) return D3DERR_INVALIDCALL;

    int w = (pp && pp->Width) ? (int)pp->Width : 1280;
    int h = (pp && pp->Height) ? (int)pp->Height : 720;

    if (!SDL_WasInit(SDL_INIT_VIDEO)) {
        if (SDL_Init(SDL_INIT_VIDEO) != 0) { *ppDevice = NULL; return D3DERR_NOTAVAILABLE; }
    }
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 2);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 1);
    SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, 1);
    SDL_GL_SetAttribute(SDL_GL_DEPTH_SIZE, 24);
    SDL_Window *win = SDL_CreateWindow("Driver: San Francisco (native D3D9 shim)",
                                       SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED,
                                       w, h, SDL_WINDOW_OPENGL | SDL_WINDOW_SHOWN);
    if (!win) { *ppDevice = NULL; return D3DERR_NOTAVAILABLE; }
    SDL_GLContext gl = SDL_GL_CreateContext(win);
    if (!gl) { SDL_DestroyWindow(win); *ppDevice = NULL; return D3DERR_NOTAVAILABLE; }

    IDirect3DDevice9 *d = calloc(1, sizeof(*d));
    d->lpVtbl = d3d9_device_vtbl();
    d->refcount = 1;
    d->window = win;
    d->glctx = gl;
    d->width = w;
    d->height = h;
    d->rs_src_blend = 5;  /* D3DBLEND_SRCALPHA */
    d->rs_dest_blend = 6; /* D3DBLEND_INVSRCALPHA */
    glViewport(0, 0, w, h);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LEQUAL);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    g_device = d;
    *ppDevice = d;
    return D3D_OK;
}

/* ================================================================== */
/* IDirect3DDevice9::CreateTexture                                    */
/* ================================================================== */
static HRESULT dev_CreateTexture(IDirect3DDevice9 *t, unsigned int w, unsigned int h, unsigned int levels,
                                 DWORD usage, DWORD fmt, DWORD pool, IDirect3DTexture9 **out) {
    (void)usage;(void)fmt;(void)pool;
    if (!t || !out) return D3DERR_INVALIDCALL;
    IDirect3DTexture9 *tex = calloc(1, sizeof(*tex));
    tex->lpVtbl = d3d9_texture_vtbl();
    tex->refcount = 1;
    tex->device = t;
    tex->width = w;
    tex->height = h;
    tex->levels = levels ? levels : 1;
    glGenTextures(1, &tex->gl_tex);
    glBindTexture(GL_TEXTURE_2D, tex->gl_tex);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, (GLsizei)w, (GLsizei)h, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
    *out = tex;
    return D3D_OK;
}

/* ================================================================== */
/* Exported D3D9 entry points                                         */
/* ================================================================== */
__attribute__((visibility("default")))
IDirect3D9 *Direct3DCreate9(DWORD sdk_version) {
    if (sdk_version != D3D_SDK_VERSION) return NULL;
    return d3d9_new();
}

__attribute__((visibility("default")))
int D3DPERF_BeginEvent(D3DCOLOR color, const char *name) { (void)color;(void)name; return 0; }

__attribute__((visibility("default")))
int D3DPERF_EndEvent(void) { return 0; }

/* ================================================================== */
/* Exported D3DX9 entry points                                        */
/* ================================================================== */
__attribute__((visibility("default")))
HRESULT D3DXGetShaderConstantTable(const void *func, void **table) { (void)func; if(table)*table=NULL; return D3D_OK; }

__attribute__((visibility("default")))
HRESULT D3DXCreateEffect(void *device, const void *src, unsigned int srclen,
                         const void *defines, void *include, DWORD flags,
                         void *pool, void *effect, void *parse_errors) {
    (void)device;(void)src;(void)srclen;(void)defines;(void)include;(void)flags;(void)pool;(void)effect;(void)parse_errors;
    return D3D_OK;
}

__attribute__((visibility("default")))
HRESULT D3DXCreateTexture(void *device, unsigned int w, unsigned int h, unsigned int mips,
                          DWORD usage, DWORD fmt, DWORD pool, IDirect3DTexture9 **out) {
    if (!device || !out) return D3DERR_INVALIDCALL;
    return ((HRESULT(*)(IDirect3DDevice9*,unsigned int,unsigned int,unsigned int,DWORD,DWORD,DWORD,IDirect3DTexture9**))
            ((IDirect3DDevice9*)device)->lpVtbl[23])((IDirect3DDevice9*)device, w, h, mips, usage, fmt, pool, out);
}

__attribute__((visibility("default")))
HRESULT D3DXCreateCubeTextureFromFileInMemoryEx(void *device, const void *src, unsigned int srclen,
                                                unsigned int size, unsigned int mips, DWORD usage, DWORD fmt,
                                                DWORD pool, DWORD filter, DWORD mipfilter, D3DCOLOR colorkey,
                                                void *info, void *palette, void **out) {
    (void)device;(void)src;(void)srclen;(void)size;(void)mips;(void)usage;(void)fmt;(void)pool;
    (void)filter;(void)mipfilter;(void)colorkey;(void)info;(void)palette;
    if (out) *out = NULL;
    return D3D_OK;
}

__attribute__((visibility("default")))
HRESULT D3DXCreateVolumeTextureFromFileInMemoryEx(void *device, const void *src, unsigned int srclen,
                                                  unsigned int size, unsigned int mips, DWORD usage, DWORD fmt,
                                                  DWORD pool, DWORD filter, DWORD mipfilter, D3DCOLOR colorkey,
                                                  void *info, void *palette, void **out) {
    (void)device;(void)src;(void)srclen;(void)size;(void)mips;(void)usage;(void)fmt;(void)pool;
    (void)filter;(void)mipfilter;(void)colorkey;(void)info;(void)palette;
    if (out) *out = NULL;
    return D3D_OK;
}

__attribute__((visibility("default")))
HRESULT D3DXSaveSurfaceToFileA(const char *filename, DWORD type, void *surface,
                               const void *palette, const RECT *rect) {
    (void)type;(void)surface;(void)palette;(void)rect;
    if (filename) { FILE *f = fopen(filename, "wb"); if (f) fclose(f); }
    return D3D_OK;
}
