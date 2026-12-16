/*
 * dsound_stub.c — "Replace Wwise audio output" component (DirectSound path).
 *
 * Wwise in Driver: San Francisco mixes to DirectSound. Driver.exe imports
 * two functions from DSOUND.dll (ordinals 11,12). This native library
 * provides DirectSoundCreate plus the standard IDirectSound /
 * IDirectSoundBuffer COM vtables, implemented as a silent engine: buffers
 * allocate zeroed PCM and "play" without producing sound. This keeps the
 * audio system initialised and non-blocking while the Wwise .pck/.fchunk
 * banks cannot be decoded.
 *
 * Build: gcc -shared -fPIC -O2 -o libdsound.so dsound_stub.c
 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>

typedef uint32_t DWORD;
typedef int32_t  HRESULT;
typedef uint32_t D3DVALUE;

#define S_OK 0
#define E_FAIL ((HRESULT)0x80004005u)
#define DS_OK 0

typedef DWORD (*pfn0)(void *);
typedef struct IDirectSoundBuffer IDirectSoundBuffer;
typedef struct IDirectSound IDirectSound;

typedef struct {
    DWORD dwSize, dwFlags, dwBufferBytes, dwReserved;
    void *lpwfxFormat;
} DSBUFFERDESC;

/* ---- IDirectSoundBuffer ---- */
struct IDirectSoundBuffer {
    void **vtbl;
    DWORD ref;
    void *data;
    DWORD size;
    int   playing;
    DWORD volume;
};

static HRESULT b_QueryInterface(IDirectSoundBuffer*t,const void*i,void**o){(void)i;if(o)*o=t;return S_OK;}
static DWORD   b_AddRef(IDirectSoundBuffer*t){return ++t->ref;}
static DWORD   b_Release(IDirectSoundBuffer*t){if(--t->ref==0){free(t->data);free(t);return 0;}return t->ref;}
static HRESULT b_GetCaps(IDirectSoundBuffer*t,void*c){(void)t;(void)c;return S_OK;}
static HRESULT b_GetCurrentPosition(IDirectSoundBuffer*t,DWORD*p,DWORD*w){(void)t;if(p)*p=0;if(w)*w=0;return S_OK;}
static HRESULT b_GetFormat(IDirectSoundBuffer*t,void*f,DWORD s,void*e){(void)t;(void)f;(void)e;(void)s;return S_OK;}
static HRESULT b_GetVolume(IDirectSoundBuffer*t,DWORD*v){if(v)*v=t?t->volume:0;return S_OK;}
static HRESULT b_GetPan(IDirectSoundBuffer*t,DWORD*v){(void)t;if(v)*v=0;return S_OK;}
static HRESULT b_GetFrequency(IDirectSoundBuffer*t,DWORD*v){(void)t;if(v)*v=44100;return S_OK;}
static HRESULT b_GetStatus(IDirectSoundBuffer*t,DWORD*s){if(s)*s=(t&&t->playing)?1:0;return S_OK;}
static HRESULT b_Initialize(IDirectSoundBuffer*t,void*a,void*b){(void)t;(void)a;(void)b;return S_OK;}
static HRESULT b_Lock(IDirectSoundBuffer*t,DWORD off,DWORD n,void**p1,DWORD*c1,void**p2,DWORD*c2,DWORD f){
    (void)off; (void)f; if(!t){if(p1)*p1=NULL;if(c1)*c1=0;if(p2)*p2=NULL;if(c2)*c2=0;return S_OK;}
    if(n==0||n>t->size)n=t->size;
    if(p1)*p1=t->data; if(c1)*c1=n; if(p2)*p2=NULL; if(c2)*c2=0; return S_OK;
}
static HRESULT b_Play(IDirectSoundBuffer*t,DWORD a,DWORD b,DWORD c){(void)a;(void)b;(void)c;if(t)t->playing=1;return S_OK;}
static HRESULT b_SetCurrentPosition(IDirectSoundBuffer*t,DWORD p){(void)t;(void)p;return S_OK;}
static HRESULT b_SetFormat(IDirectSoundBuffer*t,void*f){(void)t;(void)f;return S_OK;}
static HRESULT b_SetVolume(IDirectSoundBuffer*t,DWORD v){if(t)t->volume=v;return S_OK;}
static HRESULT b_SetPan(IDirectSoundBuffer*t,DWORD v){(void)t;(void)v;return S_OK;}
static HRESULT b_SetFrequency(IDirectSoundBuffer*t,DWORD v){(void)t;(void)v;return S_OK;}
static HRESULT b_Stop(IDirectSoundBuffer*t){if(t)t->playing=0;return S_OK;}
static HRESULT b_Unlock(IDirectSoundBuffer*t,void*a,DWORD b,void*c,DWORD d){(void)t;(void)a;(void)b;(void)c;(void)d;return S_OK;}

static void *g_buf_vtbl[20];
static void **buf_vtbl(void){
    if(!g_buf_vtbl[0]){
        g_buf_vtbl[0]=(void*)b_QueryInterface; g_buf_vtbl[1]=(void*)b_AddRef; g_buf_vtbl[2]=(void*)b_Release;
        g_buf_vtbl[3]=(void*)b_GetCaps; g_buf_vtbl[4]=(void*)b_GetCurrentPosition; g_buf_vtbl[5]=(void*)b_GetFormat;
        g_buf_vtbl[6]=(void*)b_GetVolume; g_buf_vtbl[7]=(void*)b_GetPan; g_buf_vtbl[8]=(void*)b_GetFrequency;
        g_buf_vtbl[9]=(void*)b_GetStatus; g_buf_vtbl[10]=(void*)b_Initialize; g_buf_vtbl[11]=(void*)b_Lock;
        g_buf_vtbl[12]=(void*)b_Play; g_buf_vtbl[13]=(void*)b_SetCurrentPosition; g_buf_vtbl[14]=(void*)b_SetFormat;
        g_buf_vtbl[15]=(void*)b_SetVolume; g_buf_vtbl[16]=(void*)b_SetPan; g_buf_vtbl[17]=(void*)b_SetFrequency;
        g_buf_vtbl[18]=(void*)b_Stop; g_buf_vtbl[19]=(void*)b_Unlock;
    }
    return g_buf_vtbl;
}

/* ---- IDirectSound ---- */
struct IDirectSound {
    void **vtbl;
    DWORD ref;
};

static HRESULT d_QueryInterface(IDirectSound*t,const void*i,void**o){(void)i;if(o)*o=t;return S_OK;}
static DWORD   d_AddRef(IDirectSound*t){return ++t->ref;}
static DWORD   d_Release(IDirectSound*t){if(--t->ref==0){free(t);return 0;}return t->ref;}
static HRESULT d_CreateSoundBuffer(IDirectSound*t,const DSBUFFERDESC*d,IDirectSoundBuffer**out,void*i){
    (void)t;(void)i;
    if(!out) return E_FAIL;
    IDirectSoundBuffer*b=calloc(1,sizeof(*b));
    if(!b){*out=NULL;return E_FAIL;}
    b->vtbl=buf_vtbl(); b->ref=1; b->volume=0xFFFFFFFF;
    b->size = (d && d->dwBufferBytes) ? d->dwBufferBytes : 4096;
    b->data = calloc(1, b->size);   /* silent PCM */
    if(!b->data){free(b);*out=NULL;return E_FAIL;}
    *out=b; return DS_OK;
}
static HRESULT d_GetCaps(IDirectSound*t,void*c){(void)t;(void)c;return S_OK;}
static HRESULT d_DuplicateSoundBuffer(IDirectSound*t,IDirectSoundBuffer*s,IDirectSoundBuffer**o){(void)t;(void)s;if(o)*o=NULL;return DS_OK;}
static HRESULT d_SetCooperativeLevel(IDirectSound*t,void*h,DWORD l){(void)t;(void)h;(void)l;return DS_OK;}
static HRESULT d_Compact(IDirectSound*t){(void)t;return S_OK;}
static HRESULT d_GetSpeakerConfig(IDirectSound*t,DWORD*c){(void)t;if(c)*c=0;return S_OK;}
static HRESULT d_SetSpeakerConfig(IDirectSound*t,DWORD c){(void)t;(void)c;return S_OK;}
static HRESULT d_Initialize(IDirectSound*t,const void*g){(void)t;(void)g;return S_OK;}

static void *g_ds_vtbl[11];
static void **ds_vtbl(void){
    if(!g_ds_vtbl[0]){
        g_ds_vtbl[0]=(void*)d_QueryInterface; g_ds_vtbl[1]=(void*)d_AddRef; g_ds_vtbl[2]=(void*)d_Release;
        g_ds_vtbl[3]=(void*)d_CreateSoundBuffer; g_ds_vtbl[4]=(void*)d_GetCaps; g_ds_vtbl[5]=(void*)d_DuplicateSoundBuffer;
        g_ds_vtbl[6]=(void*)d_SetCooperativeLevel; g_ds_vtbl[7]=(void*)d_Compact; g_ds_vtbl[8]=(void*)d_GetSpeakerConfig;
        g_ds_vtbl[9]=(void*)d_SetSpeakerConfig; g_ds_vtbl[10]=(void*)d_Initialize;
    }
    return g_ds_vtbl;
}

/* ---- DirectSound entry points (DSOUND.dll ordinals 11/12 are exported by name) ---- */
__attribute__((visibility("default")))
HRESULT DirectSoundCreate(const void *guid, IDirectSound **ppDS, void *outer) {
    (void)guid; (void)outer;
    if(!ppDS) return E_FAIL;
    IDirectSound*d=calloc(1,sizeof(*d));
    if(!d){*ppDS=NULL;return E_FAIL;}
    d->vtbl=ds_vtbl(); d->ref=1;
    fprintf(stderr,"[dsound] DirectSoundCreate -> silent device %p\n",(void*)d);
    *ppDS=d; return DS_OK;
}

__attribute__((visibility("default")))
HRESULT DirectSoundEnumerateA(void *cb, void *ctx) { (void)cb;(void)ctx; return DS_OK; }
__attribute__((visibility("default")))
HRESULT DirectSoundEnumerateW(void *cb, void *ctx) { (void)cb;(void)ctx; return DS_OK; }
__attribute__((visibility("default")))
HRESULT DirectSoundCaptureCreate(const void *g, void **o, void *x) { (void)g;(void)x; if(o)*o=NULL; return E_FAIL; }
