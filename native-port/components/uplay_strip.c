/*
 * uplay_strip.c — "Strip Uplay DRM" component of the Driver: San Francisco
 * native-port effort.
 *
 * Driver.exe imports 14 MSVC-mangled OrbitClient / SavegameInfo C++ methods
 * from ubiorbitapi_r2_loader.dll. ELF cannot hold the '?'/'@' characters of
 * MSVC mangling, so this native library implements the same API with readable
 * names (MSVC -> native mapping documented below) and permissive behaviour:
 * installation/launch/login report success, no online DRM gate, empty
 * savegame list. This is the DRM-strip: the game proceeds as if Uplay is
 * satisfied and offline.
 *
 * MSVC mangled name                              -> native symbol
 * ?StartLauncher@OrbitClient@...                 -> OrbitClient_StartLauncher
 * ?Update@OrbitClient@...                        -> OrbitClient_Update
 * ?GetInstallationErrorString@OrbitClient@...    -> OrbitClient_GetInstallationErrorString
 * ?GetInstallationErrorNum@OrbitClient@...       -> OrbitClient_GetInstallationErrorNum
 * ?GetLoginDetails@OrbitClient@...               -> OrbitClient_GetLoginDetails
 * ?GetRequestUniqueId@OrbitClient@...            -> OrbitClient_GetRequestUniqueId
 * ?GetSavegameList@OrbitClient@...               -> OrbitClient_GetSavegameList
 * ?RemoveSavegame@OrbitClient@...                -> OrbitClient_RemoveSavegame
 * ??0OrbitClient@...                             -> OrbitClient_ctor
 * ??1OrbitClient@...                             -> OrbitClient_dtor
 * ?GetSize@SavegameInfo@...                      -> SavegameInfo_GetSize
 * ?GetSavegameId@SavegameInfo@...                -> SavegameInfo_GetSavegameId
 * ?GetProductId@SavegameInfo@...                 -> SavegameInfo_GetProductId
 * ?GetName@SavegameInfo@...                      -> SavegameInfo_GetName
 *
 * Build: gcc -shared -fPIC -O2 -o libubiorbitapi_r2_loader.so uplay_strip.c
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

typedef uint32_t DWORD;
typedef unsigned int uint;

typedef struct OrbitClient {
    void **vtbl;          /* fake vtable slot (real type is proprietary) */
    DWORD  next_request_id;
    int    logged_in;
    int    installed;
} OrbitClient;

typedef struct SavegameInfo {
    DWORD id;
    DWORD product_id;
    DWORD size;
} SavegameInfo;

/* ---- OrbitClient lifecycle ---- */
__attribute__((visibility("default")))
OrbitClient *OrbitClient_ctor(OrbitClient *self) {
    if (!self) self = calloc(1, sizeof(*self));
    self->next_request_id = 1;
    self->logged_in = 1;         /* DRM stripped: pretend already logged in */
    self->installed = 1;         /* pretend Uplay client is installed */
    fprintf(stderr, "[uplay-strip] OrbitClient ctor\n");
    return self;
}

__attribute__((visibility("default")))
void OrbitClient_dtor(OrbitClient *self) {
    fprintf(stderr, "[uplay-strip] OrbitClient dtor\n");
    (void)self;
}

__attribute__((visibility("default")))
int OrbitClient_StartLauncher(OrbitClient *self, uint a, uint b, const char *c, const char *d) {
    (void)self;(void)a;(void)b;(void)c;(void)d;
    fprintf(stderr, "[uplay-strip] StartLauncher -> success (DRM bypassed)\n");
    return 1;  /* bool true */
}

__attribute__((visibility("default")))
void OrbitClient_Update(OrbitClient *self) { (void)self; }

__attribute__((visibility("default")))
const wchar_t *OrbitClient_GetInstallationErrorString(OrbitClient *self, const char *x) {
    (void)self;(void)x; return L"";
}

__attribute__((visibility("default")))
uint OrbitClient_GetInstallationErrorNum(OrbitClient *self) { (void)self; return 0; }

__attribute__((visibility("default")))
void OrbitClient_GetLoginDetails(OrbitClient *self, uint req, void *listener) {
    /* No-op: do not call an unknown listener vtable. Game treats login as
     * pending/offline, which the strip tolerates. */
    (void)self;(void)req;(void)listener;
    fprintf(stderr, "[uplay-strip] GetLoginDetails request=%u (offline stub)\n", req);
}

__attribute__((visibility("default")))
uint OrbitClient_GetRequestUniqueId(OrbitClient *self) {
    if (!self) return 0;
    return self->next_request_id++;
}

__attribute__((visibility("default")))
void OrbitClient_GetSavegameList(OrbitClient *self, uint req, void *listener, uint extra) {
    (void)self;(void)req;(void)extra;
    (void)listener;  /* empty list, no callback */
    fprintf(stderr, "[uplay-strip] GetSavegameList -> empty (offline)\n");
}

__attribute__((visibility("default")))
void OrbitClient_RemoveSavegame(OrbitClient *self, uint req, void *listener, uint a, uint b) {
    (void)self;(void)req;(void)listener;(void)a;(void)b;
}

/* ---- SavegameInfo accessors ---- */
__attribute__((visibility("default")))
uint SavegameInfo_GetSize(SavegameInfo *s)       { return s ? s->size : 0; }
__attribute__((visibility("default")))
uint SavegameInfo_GetSavegameId(SavegameInfo *s) { return s ? s->id : 0; }
__attribute__((visibility("default")))
uint SavegameInfo_GetProductId(SavegameInfo *s)  { return s ? s->product_id : 0; }
__attribute__((visibility("default")))
const wchar_t *SavegameInfo_GetName(SavegameInfo *s) { (void)s; return L"slot"; }
