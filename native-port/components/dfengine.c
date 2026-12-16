/*
 * dfengine.c — Native reimplementation skeleton of Ubisoft's DF Engine.
 * Part of "Reimplement DF Engine" for the Driver: San Francisco native port.
 *
 * Driver.exe imports exactly one symbol from DfEngine.dll: GetDFEngine.
 * GetDFEngine() returns a pointer to the CDFEngine singleton. The engine's
 * internal interface is proprietary; this reimplementation provides a
 * function table with the documented entry points (from DFEngine.dll string
 * tables: InitCache/InitCreativeManager/InitLogger/GetEngineParameter/...)
 * as well-behaved stubs so a caller can drive them.
 *
 * Build: gcc -shared -fPIC -O2 -o libdfengine.so dfengine.c
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef int32_t HRESULT;
typedef uint32_t DWORD;

struct CDFEngine;

/* Documented CDFEngine entry points (from DFEngine.dll string table). */
static int  e_InitCache(struct CDFEngine *e)                 { (void)e; return 1; }
static int  e_InitCreativeManager(struct CDFEngine *e)      { (void)e; return 1; }
static int  e_InitObjectRepository(struct CDFEngine *e)     { (void)e; return 1; }
static int  e_InitLogger(struct CDFEngine *e)               { (void)e; return 1; }
static int  e_InitCommon(struct CDFEngine *e)               { (void)e; return 1; }
static int  e_wStartZone(struct CDFEngine *e, const char *z){ (void)e; fprintf(stderr, "[dfengine] StartZone(%s)\n", z?z:"(null)"); return 1; }
static int  e_GetEngineParameter(struct CDFEngine *e, const char *n, char *out, DWORD cap) {
    (void)e; (void)n; if (out && cap) out[0] = 0; return 1;
}
static int  e_SetEngineParameter(struct CDFEngine *e, const char *n, const char *v) {
    (void)e; fprintf(stderr, "[dfengine] SetEngineParameter(%s=%s)\n", n?n:"?", v?v:"?"); return 1;
}
static int  e_SetNetworkEnable(struct CDFEngine *e, int on) { (void)e; (void)on; return 1; }
static int  e_SetSoundSystem(struct CDFEngine *e, int ss)   { (void)e; (void)ss; return 1; }
static int  e_SetGameWindow(struct CDFEngine *e, void *w)   { (void)e; (void)w; return 1; }
static int  e_Shutdown(struct CDFEngine *e)                 { (void)e; return 1; }

typedef struct {
    int  (*InitCache)(struct CDFEngine*);
    int  (*InitCreativeManager)(struct CDFEngine*);
    int  (*InitObjectRepository)(struct CDFEngine*);
    int  (*InitLogger)(struct CDFEngine*);
    int  (*InitCommon)(struct CDFEngine*);
    int  (*wStartZone)(struct CDFEngine*, const char*);
    int  (*GetEngineParameter)(struct CDFEngine*, const char*, char*, DWORD);
    int  (*SetEngineParameter)(struct CDFEngine*, const char*, const char*);
    int  (*SetNetworkEnable)(struct CDFEngine*, int);
    int  (*SetSoundSystem)(struct CDFEngine*, int);
    int  (*SetGameWindow)(struct CDFEngine*, void*);
    int  (*Shutdown)(struct CDFEngine*);
} CDFEngineVtbl;

struct CDFEngine {
    const CDFEngineVtbl *vtbl;
    int  initialized;
    char name[64];
};

static const CDFEngineVtbl g_vtbl = {
    e_InitCache, e_InitCreativeManager, e_InitObjectRepository, e_InitLogger,
    e_InitCommon, e_wStartZone, e_GetEngineParameter, e_SetEngineParameter,
    e_SetNetworkEnable, e_SetSoundSystem, e_SetGameWindow, e_Shutdown
};

static struct CDFEngine g_engine = { &g_vtbl, 0, "DriverSF-DFEngine-native" };

/*
 * GetDFEngine — the single export Driver.exe imports.
 * Returns the process-wide CDFEngine singleton (never NULL).
 */
__attribute__((visibility("default")))
void *GetDFEngine(void) {
    if (!g_engine.initialized) {
        g_engine.initialized = 1;
        fprintf(stderr, "[dfengine] GetDFEngine() -> native reimplementation %p\n", (void*)&g_engine);
    }
    return &g_engine;
}
