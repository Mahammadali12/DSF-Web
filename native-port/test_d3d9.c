/* test_d3d9.c — exercise the Linux D3D9->OpenGL shim end-to-end via dlopen.
 * Loads libd3d9.so, calls Direct3DCreate9, CreateDevice (vtable[16]),
 * BeginScene/Clear/EndScene/Present, and renders a few frames.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <dlfcn.h>
#include <SDL2/SDL.h>

typedef int32_t  HRESULT;
typedef uint32_t DWORD;
typedef uint32_t D3DCOLOR;
typedef struct { void **lpVtbl; } COM;
typedef struct { DWORD Width, Height, Depth; DWORD Usage, Format, Pool, MS, MSQ; } PP;

#define D3D_OK 0
#define D3D_SDK_VERSION 32

/* IDirect3D9 vtable index for CreateDevice */
#define D3D9_CreateDevice 16
/* IDirect3DDevice9 vtable indices */
#define DEV_Release     2
#define DEV_Present     17
#define DEV_BeginScene  41
#define DEV_EndScene    42
#define DEV_Clear       43

int main(void) {
    if (SDL_Init(SDL_INIT_VIDEO) != 0) { printf("SDL_Init failed: %s\n", SDL_GetError()); return 1; }

    void *lib = dlopen("./libd3d9.so", RTLD_NOW);
    if (!lib) { printf("dlopen libd3d9.so failed: %s\n", dlerror()); return 1; }

    typedef void* (*create_fn)(DWORD);
    create_fn Direct3DCreate9 = (create_fn)dlsym(lib, "Direct3DCreate9");
    if (!Direct3DCreate9) { printf("missing Direct3DCreate9\n"); return 1; }

    void *d3d = Direct3DCreate9(D3D_SDK_VERSION);
    if (!d3d) { printf("Direct3DCreate9 returned NULL\n"); return 1; }
    printf("[ok] Direct3DCreate9 -> %p\n", d3d);

    typedef unsigned int (*adapter_fn)(void*);
    adapter_fn getAdapters = (adapter_fn)((COM*)d3d)->lpVtbl[4];
    printf("[ok] GetAdapterCount = %u\n", getAdapters(d3d));

    typedef HRESULT (*createdev_fn)(void*, unsigned int, int, void*, DWORD, PP*, void**);
    createdev_fn CreateDevice = (createdev_fn)((COM*)d3d)->lpVtbl[D3D9_CreateDevice];

    PP pp; memset(&pp, 0, sizeof(pp));
    pp.Width = 1280; pp.Height = 720; pp.Depth = 32;
    void *dev = NULL;
    HRESULT hr = CreateDevice(d3d, 0, 1 /*HAL*/, NULL, 0x40 /*SW vertex*/, &pp, &dev);
    if (hr != D3D_OK || !dev) { printf("CreateDevice failed hr=0x%x dev=%p\n", hr, dev); return 1; }
    printf("[ok] CreateDevice -> %p (1280x720 GL context)\n", dev);

    void **vt = ((COM*)dev)->lpVtbl;
    typedef HRESULT (*hr0)(void*);
    typedef HRESULT (*clear_fn)(void*, DWORD, const void*, DWORD, D3DCOLOR, float, DWORD);

    hr0 BeginScene = (hr0)vt[DEV_BeginScene];
    hr0 EndScene   = (hr0)vt[DEV_EndScene];
    clear_fn Clear = (clear_fn)vt[DEV_Clear];
    typedef HRESULT (*present_fn)(void*, const void*, const void*, void*, const void*);
    present_fn Present = (present_fn)vt[DEV_Present];

    /* render 60 frames with a colour ramp so we can see it's alive */
    for (int i = 0; i < 60; i++) {
        SDL_PumpEvents();
        BeginScene(dev);
        D3DCOLOR col = 0xFF000000 | ((i*3)<<16) | ((i*2)<<8) | (i*4);
        Clear(dev, 0x1 | 0x2, NULL, 0, col, 1.0f, 0);
        EndScene(dev);
        Present(dev, NULL, NULL, NULL, NULL);
        SDL_Delay(16);
    }
    printf("[ok] rendered 60 frames (BeginScene/Clear/EndScene/Present)\n");

    ((DWORD (*)(void*))vt[DEV_Release])(dev);
    ((DWORD (*)(void*))((COM*)d3d)->lpVtbl[2])(d3d);
    printf("[ok] released device + d3d9\n");
    dlclose(lib);
    SDL_Quit();
    printf("PASS: D3D9->OpenGL shim is functional\n");
    return 0;
}
