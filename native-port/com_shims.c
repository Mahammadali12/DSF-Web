/* com_shims.c — real COM vtable objects for the DirectDraw / DirectInput8 /
 * DirectSound singletons Driver.exe asks for at startup.  Every method is a
 * 32-bit stdcall stub; the ones the game actually probes return sane values so
 * initialisation proceeds instead of calling a null vtable.
 *
 * Included by peloader.c (freestanding: uses putstr/puthex/memset_ only).
 */
typedef unsigned int  u32;
typedef int           s32;

/* generic return-0 slot; arity is only correct where we override it */
static u32 __attribute__((stdcall)) com_zero(void){ return 0; }
#define COM_SLOT (void*)com_zero

/* ---------------- IDirectDraw7 ---------------- */
static u32 __attribute__((stdcall)) dd_QueryInterface(void*self,const void*riid,void**out){ (void)self;(void)riid; if(out)*out=self; return 0; }
static u32 __attribute__((stdcall)) dd_AddRef(void*self){ (void)self; return 1; }
static u32 __attribute__((stdcall)) dd_Release(void*self){ (void)self; return 0; }
static u32 __attribute__((stdcall)) dd_SetCooperativeLevel(void*self,void*hwnd,u32 flags){ (void)self;(void)hwnd;(void)flags; return 0; }
static u32 __attribute__((stdcall)) dd_SetDisplayMode(void*self,u32 w,u32 h,u32 bpp,u32 refresh,u32 flags){
    (void)self;(void)w;(void)h;(void)bpp;(void)refresh;(void)flags; return 0;
}
static u32 __attribute__((stdcall)) dd_GetAvailableVidMem(void*self,void*caps,u32*total,u32*freev){
    (void)self;(void)caps;
    if(total)*total=64u*1024*1024;
    if(freev)*freev=32u*1024*1024;
    return 0;
}
static u32 __attribute__((stdcall)) dd_GetCaps(void*self,void*hal,void*hel){ (void)self;(void)hal;(void)hel; return 0; }
static u32 __attribute__((stdcall)) dd_GetDisplayMode(void*self,void*mode){ (void)self; if(mode)memset_(mode,0,16); return 0; }
static u32 __attribute__((stdcall)) dd_RestoreDisplayMode(void*self){ (void)self; return 0; }
static u32 __attribute__((stdcall)) dd_WaitForVerticalBlank(void*self,u32 flags,void*h){ (void)self;(void)flags;(void)h; return 0; }
static u32 __attribute__((stdcall)) dd_GetVerticalBlankStatus(void*self,int*st){ (void)self; if(st)*st=1; return 0; }
static u32 __attribute__((stdcall)) dd_GetMonitorFrequency(void*self,u32*hz){ (void)self; if(hz)*hz=60; return 0; }
static u32 __attribute__((stdcall)) dd_GetScanLine(void*self,u32*line){ (void)self; if(line)*line=0; return 0; }
static u32 __attribute__((stdcall)) dd_EnumDisplayModes(void*self,u32 f,void*d,void*ctx,void*cb){ (void)self;(void)f;(void)d;(void)ctx;(void)cb; return 0; }
static u32 __attribute__((stdcall)) dd_CreateSurface(void*self,void*desc,void**surf,void*outer){
    (void)self;(void)desc;(void)outer; if(surf)*surf=0; return 0;
}

static void *g_dd7_vtbl[24];
static u32   g_dd7_obj[2];
static void *dd7_object(void){
    if(!g_dd7_vtbl[0]){
        for(int i=0;i<24;i++) g_dd7_vtbl[i]=COM_SLOT;
        g_dd7_vtbl[0]=(void*)dd_QueryInterface; g_dd7_vtbl[1]=(void*)dd_AddRef; g_dd7_vtbl[2]=(void*)dd_Release;
        g_dd7_vtbl[6]=(void*)dd_CreateSurface;      g_dd7_vtbl[8]=(void*)dd_EnumDisplayModes;
        g_dd7_vtbl[11]=(void*)dd_GetCaps;           g_dd7_vtbl[12]=(void*)dd_GetDisplayMode;
        g_dd7_vtbl[15]=(void*)dd_GetMonitorFrequency; g_dd7_vtbl[16]=(void*)dd_GetScanLine;
        g_dd7_vtbl[17]=(void*)dd_GetVerticalBlankStatus; g_dd7_vtbl[19]=(void*)dd_RestoreDisplayMode;
        g_dd7_vtbl[20]=(void*)dd_SetCooperativeLevel; g_dd7_vtbl[21]=(void*)dd_SetDisplayMode;
        g_dd7_vtbl[22]=(void*)dd_WaitForVerticalBlank; g_dd7_vtbl[23]=(void*)dd_GetAvailableVidMem;
        g_dd7_obj[0]=(u32)g_dd7_vtbl;
    }
    return g_dd7_obj;
}

/* ---------------- IDirectInput8 ---------------- */
static u32 __attribute__((stdcall)) di_QueryInterface(void*self,const void*riid,void**out){ (void)self;(void)riid; if(out)*out=self; return 0; }
static u32 __attribute__((stdcall)) di_AddRef(void*self){ (void)self; return 1; }
static u32 __attribute__((stdcall)) di_Release(void*self){ (void)self; return 0; }
/* IDirectInputDevice8: the game immediately calls SetDataFormat, SetProperty,
 * SetCooperativeLevel, Acquire, Poll and GetDeviceState on the device. */
static u32 __attribute__((stdcall)) did_QueryInterface(void*self,const void*riid,void**out){ (void)self;(void)riid; if(out)*out=self; return 0; }
static u32 __attribute__((stdcall)) did_AddRef(void*self){ (void)self; return 1; }
static u32 __attribute__((stdcall)) did_Release(void*self){ (void)self; return 0; }
static u32 __attribute__((stdcall)) did_GetCapabilities(void*self,void*caps){ (void)self; if(caps){ memset_(caps,0,44); *(u32*)caps=44; } return 0; }
static u32 __attribute__((stdcall)) did_GetProperty(void*self,const void*guid,void*prop){ (void)self;(void)guid;(void)prop; return 0; }
static u32 __attribute__((stdcall)) did_SetProperty(void*self,const void*guid,const void*prop){ (void)self;(void)guid;(void)prop; return 0; }
static u32 __attribute__((stdcall)) did_Acquire(void*self){ (void)self; return 0; }
static u32 __attribute__((stdcall)) did_Unacquire(void*self){ (void)self; return 0; }
static u32 keyboard_object[2],mouse_object[2];
static u32 STDCALL did_GetDeviceState(void*self,u32 cb,void*data){
    if(self==keyboard_object&&cb==256&&data)memcpy_(data,keys.scan,256);
    else if(self==mouse_object&&data&&(cb==16||cb==20)){
        memcpy_(data,keys.motion,12);
        memcpy_((u8*)data+12,keys.buttons,cb-12);
        memset_(keys.motion,0,12);
    }
    else if(data)memset_(data,0,cb);
    return 0;
}
static u32 STDCALL did_GetDeviceData(void*self,u32 cb,void*data,u32*inout,u32 flags){
    if(!inout||(cb!=16&&cb!=20))return 0x80070057;
    u32 n=0;
    InputQueue *q=self==keyboard_object?&keyboard_queue:self==mouse_object?&mouse_queue:0;
    if(q){
        n=q->tail-q->head;
        if(*inout<n)n=*inout;
        if(data)for(u32 i=0;i<n;i++)
            memcpy_((u8*)data+i*cb,q->events[(q->head+i)&255],cb);
        if(!(flags&1))q->head+=n;
    }
    *inout=n;
    return 0;
}
static u32 __attribute__((stdcall)) did_SetDataFormat(void*self,const void*fmt){ (void)self;(void)fmt; return 0; }
static u32 __attribute__((stdcall)) did_SetEventNotification(void*self,void*h){ (void)self;(void)h; return 0; }
static u32 __attribute__((stdcall)) did_SetCooperativeLevel(void*self,void*hwnd,u32 flags){ (void)self;(void)hwnd;(void)flags; return 0; }
static u32 __attribute__((stdcall)) did_GetObjectInfo(void*self,void*info,u32 obj,u32 how){ (void)self;(void)info;(void)obj;(void)how; return 0; }
static u32 __attribute__((stdcall)) did_GetDeviceInfo(void*self,void*info){ (void)self;(void)info; return 0; }
static u32 __attribute__((stdcall)) did_Poll(void*self){ (void)self; return 0; }
static void *g_did_vtbl[32];
static u32   g_did_obj[2];
static void *did_object(void){
    if(!g_did_vtbl[0]){
        for(int i=0;i<32;i++) g_did_vtbl[i]=COM_SLOT;
        g_did_vtbl[0]=(void*)did_QueryInterface; g_did_vtbl[1]=(void*)did_AddRef; g_did_vtbl[2]=(void*)did_Release;
        g_did_vtbl[3]=(void*)did_GetCapabilities; g_did_vtbl[5]=(void*)did_GetProperty;
        g_did_vtbl[6]=(void*)did_SetProperty; g_did_vtbl[7]=(void*)did_Acquire;
        g_did_vtbl[8]=(void*)did_Unacquire; g_did_vtbl[9]=(void*)did_GetDeviceState;
        g_did_vtbl[10]=(void*)did_GetDeviceData; g_did_vtbl[11]=(void*)did_SetDataFormat;
        g_did_vtbl[12]=(void*)did_SetEventNotification; g_did_vtbl[13]=(void*)did_SetCooperativeLevel;
        g_did_vtbl[14]=(void*)did_GetObjectInfo; g_did_vtbl[15]=(void*)did_GetDeviceInfo;
        g_did_vtbl[25]=(void*)did_Poll;
        g_did_obj[0]=(u32)g_did_vtbl;
    }
    return g_did_obj;
}
static u32 __attribute__((stdcall)) di_CreateDevice(void*self,const void*guid,void**dev,void*outer){ (void)self;(void)guid;(void)outer; if(dev){
        *dev=did_object();
        if(guid&&*(const u32*)guid==0x6f1d2b61){
            keyboard_object[0]=(u32)g_did_vtbl;
            *dev=keyboard_object;
        }else if(guid&&*(const u32*)guid==0x6f1d2b60){
            mouse_object[0]=(u32)g_did_vtbl;
            *dev=mouse_object;
        }
    } return 0; }
static u32 __attribute__((stdcall)) di_EnumDevices(void*self,u32 type,void*cb,void*ctx,u32 flags){ (void)self;(void)type;(void)cb;(void)ctx;(void)flags; return 0; }
static u32 __attribute__((stdcall)) di_GetDeviceStatus(void*self,const void*guid){ (void)self;(void)guid; return 0; }
static u32 __attribute__((stdcall)) di_ConfigureDevices(void*self,void*cb,void*p1,void*p2,void*p3){ (void)self;(void)cb;(void)p1;(void)p2;(void)p3; return 0; }

static void *g_di8_vtbl[9];
static u32   g_di8_obj[2];
static void *di8_object(void){
    if(!g_di8_vtbl[0]){
        for(int i=0;i<9;i++) g_di8_vtbl[i]=COM_SLOT;
        g_di8_vtbl[0]=(void*)di_QueryInterface; g_di8_vtbl[1]=(void*)di_AddRef; g_di8_vtbl[2]=(void*)di_Release;
        g_di8_vtbl[3]=(void*)di_CreateDevice;   g_di8_vtbl[4]=(void*)di_EnumDevices;
        g_di8_vtbl[5]=(void*)di_GetDeviceStatus; g_di8_vtbl[7]=(void*)di_ConfigureDevices;
        g_di8_obj[0]=(u32)g_di8_vtbl;
    }
    return g_di8_obj;
}

/* ---------------- IDirectSound ---------------- */
static u32 __attribute__((stdcall)) ds_QueryInterface(void*self,const void*riid,void**out){ (void)self;(void)riid; if(out)*out=self; return 0; }
static u32 __attribute__((stdcall)) ds_AddRef(void*self){ (void)self; return 1; }
static u32 __attribute__((stdcall)) ds_Release(void*self){ (void)self; return 0; }
static u32 __attribute__((stdcall)) ds_CreateSoundBuffer(void*self,const void*desc,void**buf,void*outer){
    (void)self;(void)desc;(void)outer; if(buf)*buf=0; return 0x80004005u;
}
static u32 __attribute__((stdcall)) ds_GetCaps(void*self,void*caps){ (void)self; if(caps)memset_(caps,0,96); return 0; }
static u32 __attribute__((stdcall)) ds_SetCooperativeLevel(void*self,void*hwnd,u32 level){ (void)self;(void)hwnd;(void)level; return 0; }
static u32 __attribute__((stdcall)) ds_DuplicateSoundBuffer(void*self,void*src,void**out){ (void)self;(void)src; if(out)*out=0; return 0; }
static u32 __attribute__((stdcall)) ds_GetSpeakerConfig(void*self,u32*cfg){ (void)self; if(cfg)*cfg=0; return 0; }
static u32 __attribute__((stdcall)) ds_SetSpeakerConfig(void*self,u32 cfg){ (void)self;(void)cfg; return 0; }
static u32 __attribute__((stdcall)) ds_Initialize(void*self,const void*guid){ (void)self;(void)guid; return 0; }

static void *g_ds_vtbl[11];
static u32   g_ds_obj[2];
static void *ds_object(void){
    if(!g_ds_vtbl[0]){
        for(int i=0;i<11;i++) g_ds_vtbl[i]=COM_SLOT;
        g_ds_vtbl[0]=(void*)ds_QueryInterface; g_ds_vtbl[1]=(void*)ds_AddRef; g_ds_vtbl[2]=(void*)ds_Release;
        g_ds_vtbl[3]=(void*)ds_CreateSoundBuffer; g_ds_vtbl[4]=(void*)ds_GetCaps;
        g_ds_vtbl[5]=(void*)ds_DuplicateSoundBuffer; g_ds_vtbl[6]=(void*)ds_SetCooperativeLevel;
        g_ds_vtbl[8]=(void*)ds_GetSpeakerConfig; g_ds_vtbl[9]=(void*)ds_SetSpeakerConfig;
        g_ds_vtbl[10]=(void*)ds_Initialize;
        g_ds_obj[0]=(u32)g_ds_vtbl;
    }
    return g_ds_obj;
}
