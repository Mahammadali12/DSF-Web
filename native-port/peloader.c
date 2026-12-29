/* peloader.c — 32-bit in-process PE32 loader/bridge for Driver.exe.
 *
 * Maps a PE32 (i386) image at its fixed base, resolves relocations (none for
 * Driver.exe: RELOCS_STRIPPED), rebinds the import address table to native
 * 32-bit stdcall shim implementations (the "replace DirectX/DFEngine/Uplay/
 * Bink/XInput/DirectSound" components) and to a KERNEL32/USER32 subset, then
 * transfers control to the PE entry point.
 *
 * Freestanding: no libc. Built -m32 -static -nostdlib, runs natively
 * (kernel IA32 emulation) or under qemu-i386-static.
 *
 * Build:
 *   gcc -m32 -static -nostdlib -ffreestanding -fno-stack-protector \
 *       -fno-pic -no-pie -fno-builtin -O2 -o peloader peloader.c
 */
typedef unsigned char      u8;
typedef unsigned short     u16;
typedef unsigned int       u32;
typedef unsigned long long u64;
typedef int                s32;

/* ---------------- syscalls (i386 int 0x80) ---------------- */
static inline long sc3(long n,long a,long b,long c){
    long r; __asm__ volatile("int $0x80":"=a"(r):"a"(n),"b"(a),"c"(b),"d"(c):"memory"); return r;
}
static long sys_open(const char*p,long f,long m){ long r; __asm__ volatile("int $0x80":"=a"(r):"a"(5),"b"(p),"c"(f),"d"(m):"memory"); return r; }
static long sys_read(long fd,void*b,long n){ long r; __asm__ volatile("int $0x80":"=a"(r):"a"(3),"b"(fd),"c"(b),"d"(n):"memory"); return r; }
static long sys_write(long fd,const void*b,long n){ long r; __asm__ volatile("int $0x80":"=a"(r):"a"(4),"b"(fd),"c"(b),"d"(n):"memory"); return r; }
static long sys_close(long fd){ long r; __asm__ volatile("int $0x80":"=a"(r):"a"(6),"b"(fd):"memory"); return r; }
static long sys_lseek(long fd,long off,long wh){ long r; __asm__ volatile("int $0x80":"=a"(r):"a"(19),"b"(fd),"c"(off),"d"(wh):"memory"); return r; }
static long sys_mkdir(const char*p,long mode){ long r; __asm__ volatile("int $0x80":"=a"(r):"a"(39),"b"(p),"c"(mode):"memory"); return r; }
static long sys_gettid(void){ long r; __asm__ volatile("int $0x80":"=a"(r):"a"(224):"memory"); return r; }
static long sys_sched_yield(void){ long r; __asm__ volatile("int $0x80":"=a"(r):"a"(158):"memory"); return r; }
static long sys_futex(volatile void*addr,int op,long val,const void*timeout,void*addr2,long val3){
    (void)val3;
    long r;
    __asm__ volatile(
        "int $0x80"
        : "=a"(r)
        : "a"(240), "b"(addr), "c"(op), "d"(val), "S"(timeout), "D"(addr2)
        : "memory"
    );
    return r;
}
static void sys_exit_thread(long c){ __asm__ volatile("int $0x80"::"a"(1),"b"(c)); for(;;){} }
static void sys_exit(long c){ __asm__ volatile("int $0x80"::"a"(252),"b"(c)); for(;;){} }
static inline void spin_lock(volatile u32 *l){ while(__sync_lock_test_and_set(l,1)){ __asm__ volatile("pause"); } }
static inline void spin_unlock(volatile u32 *l){ __sync_lock_release(l); }
/* old_mmap (syscall 90) honours MAP_FIXED here; mmap2(192) is refused. */
static void *sys_mmap(void*addr,long len,long prot,long flags,long fd,long off){
    long r;
    unsigned long args[6] = {(unsigned long)addr, len, prot, flags, (unsigned long)fd, off};
    __asm__ volatile(
        "int $0x80"
        : "=a"(r)
        : "a"(90), "b"(args)
        : "memory"
    );
    return (void*)r;
}
#define PROT_R 1
#define PROT_W 2
#define PROT_X 4
#define MAP_PRIV 0x02
#define MAP_ANON 0x20
#define MAP_FIXED 0x10

/* clone flags */
#define CLONE_VM        0x00000100
#define CLONE_FS        0x00000200
#define CLONE_FILES     0x00000400
#define CLONE_SIGHAND   0x00000800
#define CLONE_THREAD    0x00010000
#define CLONE_SETTLS    0x00080000
#define CLONE_PARENT_SETTID 0x00100000
#define CLONE_CHILD_CLEARTID 0x01000000

/* futex operations */
#define FUTEX_WAIT      0
#define FUTEX_WAKE      1

/* ---------------- tiny libc ---------------- */
static void *memcpy_(void*d,const void*s,u32 n){u8*a=d;const u8*b=s;while(n--)*a++=*b++;return d;}
static void *memset_(void*d,int c,u32 n){u8*a=d;while(n--)*a++=(u8)c;return d;}
static u32 strlen_(const char*s){u32 n=0;while(s&&s[n])n++;return n;}
static int strcmp_(const char*a,const char*b){while(*a&&*a==*b){a++;b++;}return (u8)*a-(u8)*b;}
static int strcasecmp_(const char*a,const char*b){
    while(*a&&*b){char x=*a,y=*b;if(x>='A'&&x<='Z')x+=32;if(y>='A'&&y<='Z')y+=32;if(x!=y)return (u8)x-(u8)y;a++;b++;}
    return (u8)*a-(u8)*b;
}
static void putstr(const char*s){ if(s) sys_write(2,s,strlen_(s)); }
static void puthex(u32 v){ char b[11]; b[0]='0';b[1]='x'; for(int i=0;i<8;i++){ int s=(7-i)*4; int d=(v>>s)&0xf; b[2+i]= d<10?'0'+d:'a'+d-10;} b[10]=0; putstr(b); }
static void putdec(u32 v){ char b[12]; int i=11; b[i]=0; if(!v){b[--i]='0';} else { while(v){b[--i]='0'+v%10; v/=10;} } putstr(&b[i]); }

/* bump allocator over mmap (thread-safe) */
static u8 *g_heap=0; static u32 g_heap_left=0;
static volatile u32 g_heap_lock=0;
static void *xalloc(u32 n){
    n=(n+15)&~15u;
    spin_lock(&g_heap_lock);
    if(n>g_heap_left){ u32 chunk=n+65536; static u32 next=0x10000000;u8*p=sys_mmap((void*)next,chunk,PROT_R|PROT_W|PROT_X,MAP_PRIV|MAP_ANON,-1,0); if((u32)p >= 0xfffff001u){ spin_unlock(&g_heap_lock); return 0; } next=((u32)p+chunk+65535)&~65535u;g_heap=p; g_heap_left=chunk; }
    void*r=g_heap; g_heap+=n; g_heap_left-=n;
    spin_unlock(&g_heap_lock);
    return r;
}

static u8 *g_base;
static u8 *g_peb=0;
static u32 g_pe_tls_start=0, g_pe_tls_sz=0, g_pe_tls_zf=0, g_pe_tls_idx=1;

/* TEB->ThreadLocalStoragePointer array, wired to fs:0x2c; set in setup_tls. */
static u32 *g_tlsarr;

static inline u8 *cur_teb(void){
    u32 p=0;
    __asm__ volatile("mov %%fs:0x18, %0":"=r"(p));
    return (u8*)p;
}

/* Set up a Windows TEB/PEB and point FS at the TEB via set_thread_area,
 * so PE code that reads fs:[0]/fs:[0x18]/fs:[0x2c]/fs:[0x30] works. */
static void setup_tls(void){
    u8* teb = (u8*)xalloc(0x1000);
    u8* peb = (u8*)xalloc(0x1000);
    u32* tlsarr = (u32*)xalloc(64*4);
    memset_(teb,0,0x1000); memset_(peb,0,0x1000); memset_(tlsarr,0,64*4);
    g_peb = peb;
    *(u32*)(peb+0x08) = (u32)g_base;   /* PEB->ImageBaseAddress */
    *(u32*)(teb+0x00) = 0xFFFFFFFF;    /* TEB->ExceptionList (SEH end) */
    *(u32*)(teb+0x04) = 0xBFFFF000u;   /* StackBase */
    *(u32*)(teb+0x08) = 0xBF000000u;   /* StackLimit */
    *(u32*)(teb+0x18) = (u32)teb;      /* TEB->Self */
    *(u32*)(teb+0x20) = 1234;          /* ClientId.UniqueProcess */
    *(u32*)(teb+0x24) = (u32)sys_gettid(); /* ClientId.UniqueThread */
    *(u32*)(teb+0x2C) = (u32)tlsarr;   /* ThreadLocalStoragePointer */
    *(u32*)(teb+0x30) = (u32)peb;      /* ProcessEnvironmentBlock */
    *(u32*)(teb+0xF80) = 0xFFFFFFFFu;  /* main thread slot = -1 */
    g_tlsarr = tlsarr;
    struct { u32 entry; u32 base; u32 limit; u32 flags; } desc;
    desc.entry=(u32)-1; desc.base=(u32)teb; desc.limit=0xFFFFF; desc.flags=0x51;
    long r; __asm__ volatile("int $0x80":"=a"(r):"a"(243),"b"(&desc):"memory");
    if(r==0){
        u32 sel=((desc.entry&0xffff)<<3)|3;
        __asm__ volatile("mov %0, %%fs"::"r"((u16)sel));
        putstr("[loader] TEB/PEB installed, FS sel="); puthex(sel); putstr("\n");
    } else { putstr("[loader] set_thread_area failed\n"); }
}

/* ---------------- PE structures ---------------- */
typedef struct { u16 e_magic; u8 e_pad[0x3C-2]; u32 e_lfanew; } DOS;
typedef struct {
    u16 Machine, NumberOfSections; u32 TimeDateStamp, PtrSym, NumSym; u16 SizeOpt, Characteristics;
} COFF;
typedef struct {
    u16 Magic; u8 MajorLinker, MinorLinker; u32 SizeCode, SizeInit, SizeUninit, EntryPoint, BaseOfCode, BaseOfData;
    u32 ImageBase, SectionAlignment, FileAlignment; u16 OsMajor,OsMinor,ImgMajor,ImgMinor,SubsysMajor,SubsysMinor; u32 Win32Ver;
    u32 SizeImage, SizeHeaders, CheckSum; u16 Subsystem, DllChar; u32 StackReserve,StackCommit,HeapReserve,HeapCommit,LoaderFlags,NumRva;
    u32 DataDir[16*2];
} OPT;
typedef struct { u8 Name[8]; u32 VSize, VAddr, RSize, RPtr, PtrReloc, PtrLine; u16 NumReloc, NumLine; u32 Characteristics; } SECTION;
typedef struct { u32 OrigFirstThunk, TimeStamp, Forwarder, NameRva, FirstThunk; } IMPORTDESC;
typedef struct { u32 StartRaw, EndRaw, IndexAddr, Callbacks, ZeroFill, Characteristics; } TLSDIR;

#define IS(x) (((OPT*)(x))->)
static u32 rva2off(OPT*o, SECTION*s, u32 nsec, u32 rva){
    if(rva < o->SizeHeaders) return rva;
    for(u32 i=0;i<nsec;i++){ if(rva>=s[i].VAddr && rva<s[i].VAddr+ (s[i].VSize?s[i].VSize:s[i].RSize)) return s[i].RPtr+(rva-s[i].VAddr); }
    return 0;
}

/* ---------------- image state ---------------- */
static u8  *g_base=0;
static u32  g_iat_missing=0, g_iat_bound=0;
static char g_missing_last[128];

/* ---------------- stdcall shim macros ---------------- */
#define STDCALL __attribute__((stdcall))
#define EXPORT(name, ret) ret STDCALL name

/* ---- Replace DirectX 9 (in-process 32-bit COM objects) ---- */
static int g_win_w=1280, g_win_h=720;   /* client size, shared with the USER32 shims */
static u32 g_hwnd=0x00010001;
static u32 draw_calls;
static void __attribute__((used)) d3d9_note(const char *n){
    static u32 budget=12;
    if(strcmp_(n,"SetSamplerState")==0 || strcmp_(n,"SetRenderState")==0 || strcmp_(n,"SetTextureStageState")==0) return;
    if(budget){budget--; putstr("[d3d9] "); putstr(n); putstr("\n"); }
}
#include "d3d9_gen.h"

#include "resource.inc"
typedef struct { void **vt; u32 ref; u32 kind; u32 pad[5],pool,uploaded; Mapping levels[16]; } D3DOBJ;
static D3DOBJ g_d3d9_obj, g_dev9_obj;

static void fill_caps(u32 *p){                     /* D3DCAPS9, 0x12C bytes */
    memset_(p,0,0x12C);
    p[0]=1;                       /* DeviceType = HAL */
    p[1]=0;                       /* AdapterOrdinal */
    p[2]=0x00020000;              /* Caps: READ_SCANLINE */
    p[7]=0x01014a00;              /* DevCaps: HWTRANSFORMANDLIGHT|HWRASTERIZATION|DRAWPRIMTLVERTEX|CANRENDERAFTERFLIP|NPATCHES */
    p[8]=0x0000000f;              /* PrimitiveMiscCaps */
    p[9]=0x0003f3f1;              /* RasterCaps */
    p[10]=0x000000ff;             /* ZCmpCaps */
    p[11]=0x000003ff;             /* SrcBlendCaps */
    p[12]=0x000003ff;             /* DestBlendCaps */
    p[13]=0x000000ff;             /* AlphaCmpCaps */
    p[14]=0x0008e47f;             /* ShadeCaps */
    p[15]=0x00020035;             /* TextureCaps */
    p[16]=0x03030300;             /* TextureFilterCaps */
    p[17]=0x03030300;             /* CubeTextureFilterCaps */
    p[18]=0x03030300;             /* VolumeTextureFilterCaps */
    p[19]=0x0000033f;             /* TextureAddressCaps */
    p[20]=0x0000033f;             /* VolumeTextureAddressCaps */
    p[21]=0x00000001;             /* LineCaps */
    p[22]=8192; p[23]=8192;       /* MaxTextureWidth/Height */
    p[24]=2048;                   /* MaxVolumeExtent */
    p[25]=8192;                   /* MaxTextureRepeat */
    p[26]=8192;                   /* MaxTextureAspectRatio */
    p[27]=16;                     /* MaxAnisotropy */
    p[34]=0x000001ff;             /* StencilCaps */
    p[35]=0x02000000;             /* FVFCaps */
    p[36]=0x00ffffff;             /* TextureOpCaps */
    p[37]=8;                      /* MaxTextureBlendStages */
    p[38]=8;                      /* MaxSimultaneousTextures */
    p[39]=0x0000017f;             /* VertexProcessingCaps */
    p[40]=8;                      /* MaxActiveLights */
    p[41]=6;                      /* MaxUserClipPlanes */
    p[42]=4;                      /* MaxVertexBlendMatrices */
    p[43]=255;                    /* MaxVertexBlendMatrixIndex */
    p[44]=0x42000000;             /* MaxPointSize = 32.0f */
    p[45]=0x000fffff;             /* MaxPrimitiveCount */
    p[46]=0x00ffffff;             /* MaxVertexIndex */
    p[47]=16;                     /* MaxStreams */
    p[48]=255;                    /* MaxStreamStride */
    p[49]=0xfffe0300;             /* VertexShaderVersion = vs_3_0 */
    p[50]=256;                    /* MaxVertexShaderConst */
    p[51]=0xffff0300;             /* PixelShaderVersion = ps_3_0 */
    p[52]=0x3f800000;             /* PixelShader1xMaxValue = 1.0f */
    p[59]=0x00303ff;              /* DeclTypes */
    p[60]=4;                      /* NumSimultaneousRTs */
    p[61]=0x00030300;             /* StretchRectFilterCaps */
    p[62]=2; p[63]=512; p[64]=2; p[65]=512;   /* VS20Caps */
    p[66]=2; p[67]=512; p[68]=2; p[69]=512;   /* PS20Caps */
    p[70]=0x00030300;             /* VertexTextureFilterCaps */
    p[71]=65535; p[72]=65535;     /* Max*ShaderInstructionsExecuted */
    p[73]=32768; p[74]=32768;     /* Max*Shader30InstructionSlots */
}

static void fill_display_mode(u32 *p,u32 w,u32 h){ p[0]=w; p[1]=h; p[2]=60; p[3]=22; } /* 22 = D3DFMT_X8R8G8B8 */

/* IDirect3D9 */
static u32 STDCALL d3d9_GetAdapterCount(void *s){ (void)s; return 1; }
static u32 STDCALL d3d9_GetAdapterMonitor(void *s,u32 a){ (void)s;(void)a; return 1; }
/* index 14 is invoked from 0xbb0394 with 3 stack args, so declare it that way */
static long STDCALL d3d9_i14(void *s,void*a,void*b,void*c){
    (void)s;
    putstr("[d3d9] i14 "); puthex((u32)a); putstr(" "); puthex((u32)b); putstr(" "); puthex((u32)c); putstr("\n");
    return 0;
}
static long STDCALL d3d9_GetAdapterIdentifier(void *s,u32 a,u32 f,void*id){
    (void)s;(void)a;(void)f;
    if(!id) return -1;
    memset_(id,0,0x44C);
    const char *d="SDL2/OpenGL 32-bit shim"; char *dd=(char*)id+512;
    for(u32 i=0;d[i];i++) dd[i]=d[i];
    u32 *q=(u32*)id;
    q[(512+512+32)/4]   = 0x10de;   /* DriverVersion low */
    q[(512+512+32)/4+1] = 0x00000001;
    q[(512+512+32+8)/4]     = 0x10de;  /* VendorId = NVIDIA */
    q[(512+512+32+8)/4+1]   = 0x0400;  /* DeviceId */
    return 0;
}
static long STDCALL d3d9_GetAdapterDisplayMode(void *s,u32 a,void*dm){
    (void)s;(void)a; if(dm) fill_display_mode((u32*)dm,1280,720); return 0;
}
static long STDCALL d3d9_GetDeviceCaps(void *s,u32 a,u32 t,void*caps){
    (void)s;(void)a;(void)t; if(caps) fill_caps((u32*)caps); return 0;
}
static u32 STDCALL d3d9_GetAdapterModeCount(void *s,u32 a,u32 f){ (void)s;(void)a;(void)f; return 1; }
static long STDCALL d3d9_EnumAdapterModes(void *s,u32 a,u32 f,u32 mode,void*dm){
    (void)s;(void)a;(void)f;
    if(mode) return -1;                      /* one mode per format */
    if(dm) fill_display_mode((u32*)dm,1280,720);
    return 0;
}
static long STDCALL d3d9_CheckDeviceType(void *s,u32 a,u32 t,u32 af,u32 bf,u32 win){ (void)s;(void)a;(void)t;(void)af;(void)bf;(void)win; return 0; }
static long STDCALL d3d9_CheckDeviceFormat(void *s,u32 a,u32 t,u32 af,u32 us,u32 rt,u32 cf){ (void)s;(void)a;(void)t;(void)af;(void)us;(void)rt;(void)cf; return 0; }
static long STDCALL d3d9_CheckDeviceMultiSampleType(void *s,u32 a,u32 t,u32 f,u32 win,u32 ms,u32*ql){ (void)s;(void)a;(void)t;(void)f;(void)win;(void)ms; if(ql)*ql=1; return 0; }
static long STDCALL d3d9_CheckDepthStencilMatch(void *s,u32 a,u32 t,u32 af,u32 rtf,u32 dsf){ (void)s;(void)a;(void)t;(void)af;(void)rtf;(void)dsf; return 0; }
static long STDCALL dev_TestCooperativeLevel(void*);
static u32  STDCALL dev_GetAvailableTextureMem(void*);
static long STDCALL dev_GetDirect3D(void*,void**);
static long STDCALL dev_GetDeviceCaps(void*,void*);
static long STDCALL dev_GetDisplayMode(void*,u32,void*);
static long STDCALL dev_GetCreationParameters(void*,void*);
static long STDCALL dev_Reset(void*,void*);
static long STDCALL dev_Present(void*,void*,void*,u32,void*);
static long STDCALL dev_BeginScene(void*);
static long STDCALL dev_EndScene(void*);
static long STDCALL dev_Clear(void*,u32,void*,u32,u32,float,u32);
static long STDCALL dev_CreateQuery(void*,u32,void**);
static long STDCALL dev_CreateTexture(void*,u32,u32,u32,u32,u32,u32,void**,void*);
static long STDCALL dev_CreateVertexBuffer(void*,u32,u32,u32,u32,void**,void*);
static long STDCALL dev_CreateIndexBuffer(void*,u32,u32,u32,u32,void**,void*);
static long STDCALL dev_CreateVertexDeclaration(void*,const void*,void**);
static long STDCALL dev_CreateVertexShader(void*,const void*,void**);
static long STDCALL dev_CreatePixelShader(void*,const void*,void**);
static long STDCALL dev_SetVertexShader(void*,u32);
static long STDCALL dev_GetVertexShader(void*,u32*);
static long STDCALL dev_SetPixelShader(void*,u32);
static long STDCALL dev_GetPixelShader(void*,u32*);
static long STDCALL dev_SetVertexDeclaration(void*,void*);
static long STDCALL dev_GetVertexDeclaration(void*,void**);
static long STDCALL dev_GetBackBuffer(void*,u32,u32,u32,void**);
static long STDCALL dev_GetRenderTarget(void*,u32,void**);
static long STDCALL dev_GetDepthStencilSurface(void*,void**);
static long STDCALL dev_CreateDepth(void*,u32,u32,u32,u32,u32,u32,void**,void*);
static long STDCALL dev_CreateRenderTarget(void*,u32,u32,u32,u32,u32,u32,void**,void*);
static long STDCALL dev_CreateOffscreenPlainSurface(void*,u32,u32,u32,u32,void**,void*);
static u32 STDCALL res_AddRef(void*),res_Release(void*);
static long STDCALL res_QueryInterface(void*,void*,void**);
static D3DOBJ *d3d9_new(void**,u32);
#include "effect.inc"
#include "draw.inc"
static long STDCALL d3d9_CreateDevice(void *s,u32 adapter,u32 devtype,u32 hwnd,u32 flags,void*pp,void**out){
    (void)s;(void)adapter;(void)devtype;(void)flags;
    u32 *p=(u32*)pp;
    if(p){
        if(p[0]&&p[1]){ g_win_w=p[0]; g_win_h=p[1]; }
        putstr("[d3d9] CreateDevice "); putdec(g_win_w); putstr("x"); putdec(g_win_h);
        putstr(" windowed="); putdec(p[8]); putstr(" hwnd=0x"); puthex(hwnd); putstr("\n");
    }
    if(!g_dev9_obj.vt){
        g_dev9_vtbl[3]=(void*)dev_TestCooperativeLevel;
        g_dev9_vtbl[4]=(void*)dev_GetAvailableTextureMem;
        g_dev9_vtbl[6]=(void*)dev_GetDirect3D;
        g_dev9_vtbl[7]=(void*)dev_GetDeviceCaps;
        g_dev9_vtbl[8]=(void*)dev_GetDisplayMode;
        g_dev9_vtbl[9]=(void*)dev_GetCreationParameters;
        g_dev9_vtbl[16]=(void*)dev_Reset;
        g_dev9_vtbl[17]=(void*)dev_Present;
        g_dev9_vtbl[41]=(void*)dev_BeginScene;
        g_dev9_vtbl[42]=(void*)dev_EndScene;
        g_dev9_vtbl[43]=(void*)dev_Clear;
        g_dev9_vtbl[18]=(void*)dev_GetBackBuffer;
        g_dev9_vtbl[23]=(void*)dev_CreateTexture;
        g_dev9_vtbl[26]=(void*)dev_CreateVertexBuffer;
        g_dev9_vtbl[27]=(void*)dev_CreateIndexBuffer;
        g_dev9_vtbl[28]=(void*)dev_CreateRenderTarget;
        g_dev9_vtbl[29]=(void*)dev_CreateDepth;
        g_dev9_vtbl[36]=(void*)dev_CreateOffscreenPlainSurface;
        g_dev9_vtbl[34]=stretch;
        g_dev9_vtbl[35]=color_fill;
        g_dev9_vtbl[37]=bind_target;
        g_dev9_vtbl[38]=(void*)dev_GetRenderTarget;
        g_dev9_vtbl[39]=bind_depth;
        g_dev9_vtbl[40]=(void*)dev_GetDepthStencilSurface;
        g_dev9_vtbl[47]=set_viewport;
        g_dev9_vtbl[48]=get_viewport;
        g_dev9_vtbl[75]=set_scissor;
        g_dev9_vtbl[76]=get_scissor;
        g_dev9_vtbl[57]=set_state;
        g_dev9_vtbl[69]=set_sampler;
        g_dev9_vtbl[65]=bind_texture; g_dev9_vtbl[100]=bind_stream; g_dev9_vtbl[104]=bind_indices;
        g_dev9_vtbl[81]=draw_arrays; g_dev9_vtbl[82]=draw_indexed;
        g_dev9_vtbl[83]=draw_up; g_dev9_vtbl[84]=draw_indexed_up;
        g_dev9_vtbl[86]=(void*)dev_CreateVertexDeclaration;
        g_dev9_vtbl[87]=(void*)dev_SetVertexDeclaration;
        g_dev9_vtbl[88]=(void*)dev_GetVertexDeclaration;
        g_dev9_vtbl[91]=(void*)dev_CreateVertexShader;
        g_dev9_vtbl[92]=(void*)dev_SetVertexShader;
        g_dev9_vtbl[93]=(void*)dev_GetVertexShader;
        g_dev9_vtbl[106]=(void*)dev_CreatePixelShader;
        g_dev9_vtbl[107]=(void*)dev_SetPixelShader;
        g_dev9_vtbl[108]=(void*)dev_GetPixelShader;
        g_dev9_vtbl[118]=(void*)dev_CreateQuery;
    }
    g_dev9_obj.vt=g_dev9_vtbl; g_dev9_obj.ref=1; g_dev9_obj.kind=1;
    if(out)*out=&g_dev9_obj;
    return 0;
}

/* ---- D3D9 resource objects (query / buffer / texture / surface) ---- */
/* Surface views are acquired and released on each render pass. Recycle
 * their wrappers, retaining the parent texture until the last Release. */
static D3DOBJ *free_views;
static volatile u32 view_lock;
static D3DOBJ *d3d9_new(void **vt,u32 kind){
    D3DOBJ *o=0;
    if(kind==0x21){
        spin_lock(&view_lock);
        o=free_views;
        if(o)free_views=(D3DOBJ*)o->pad[0];
        spin_unlock(&view_lock);
    }
    if(!o)o=xalloc(sizeof(D3DOBJ));
    if(!o) return 0;
    memset_(o,0,sizeof(D3DOBJ));
    o->vt=vt; o->ref=1; o->kind=kind;
    return o;
}
#define SELF(s) ((D3DOBJ*)(s))

static long STDCALL res_QueryInterface(void*s,void*a,void**b){ (void)s;(void)a; if(b)*b=0; return 0; }
static u32  STDCALL res_AddRef(void*s){ return __sync_add_and_fetch(&SELF(s)->ref,1); }
static u32  STDCALL res_Release(void*s){ 
    u32 count=__sync_sub_and_fetch(&SELF(s)->ref,1);
    if(!count){
        if(graphics&&(SELF(s)->uploaded||SELF(s)->kind==0x22||
            (SELF(s)->kind==0x30&&(SELF(s)->pad[4]&3))))send_header(RELEASE,(u32)s,0);
        if(SELF(s)->kind==0x21)res_Release((void*)SELF(s)->pad[0]);
        for(int i=0;i<16;i++)resource_free(&SELF(s)->levels[i]);
        if(SELF(s)->kind==0x21){
            spin_lock(&view_lock);
            SELF(s)->pad[0]=(u32)free_views;
            free_views=s;
            spin_unlock(&view_lock);
        }
    }
    return count;
}
static long STDCALL res_GetDevice(void*s,void**d){ (void)s; if(d)*d=&g_dev9_obj; return 0; }
static long STDCALL res_SetPrivateData(void*s,void*a,u32 b,const void*c,u32 d){ (void)s;(void)a;(void)b;(void)c;(void)d; return 0; }
static long STDCALL res_GetPrivateData(void*s,void*a,void*b,u32*c){ (void)s;(void)a;(void)b; if(c)*c=0; return -1; }
static long STDCALL res_FreePrivateData(void*s,void*a){ (void)s;(void)a; return 0; }
static u32  STDCALL res_SetPriority(void*s,u32 p){ (void)s;(void)p; return 0; }
static u32  STDCALL res_GetPriority(void*s){ (void)s; return 0; }
static void STDCALL res_PreLoad(void*s){ (void)s; }
static u32  STDCALL res_GetType(void*s){ return SELF(s)->kind; }

/* IDirect3DQuery9 */
static u32  STDCALL q_GetQueryType(void*s){ return SELF(s)->pad[0]; }
static u32  STDCALL q_GetDataSize(void*s){ (void)s; return 4; }
static long STDCALL q_Issue(void*s,u32 f){ (void)s;(void)f; return 0; }
static long STDCALL q_GetData(void*s,void*p,u32 n,u32 f){ (void)s;(void)f; if(p&&n){memset_(p,0,n); if(n>=4) *(u32*)p=SELF(s)->pad[0]==9?1024:1;} return 0; }
static void *g_query_vtbl[8]={(void*)res_QueryInterface,(void*)res_AddRef,(void*)res_Release,
    (void*)res_GetDevice,(void*)q_GetQueryType,(void*)q_GetDataSize,(void*)q_Issue,(void*)q_GetData};

static long STDCALL dev_CreateQuery(void*s,u32 type,void**out){
    (void)s;(void)type;
    D3DOBJ*o=d3d9_new(g_query_vtbl,0x10);
    if(o)o->pad[0]=type;
    if(out)*out=o;
    return o?0:-1;
}

/* IDirect3DSurface9 */
static long STDCALL tex_GetLevelDesc(void*,u32,void*);
static long STDCALL tex_LockRect(void*,u32,void*,void*,u32);
static long STDCALL sfc_GetDesc(void*s,void*d){
    D3DOBJ *o=s;
    if(o->kind==0x21)return tex_GetLevelDesc((void*)o->pad[0],o->pad[1],d);
    return tex_GetLevelDesc(s,0,d);
}
static long STDCALL sfc_GetContainer(void*s,void*a,void**b){
    if(!b)return 0x80070057;
    *b=SELF(s)->kind==0x21?(void*)SELF(s)->pad[0]:0;
    if(!*b)return 0x80004002;
    res_AddRef(*b);
    return 0;
}
static long STDCALL sfc_LockRect(void*s,void*r,void*rect,u32 flags){
    D3DOBJ *o=s;
    if(o->kind==0x21)return tex_LockRect((void*)o->pad[0],o->pad[1],r,rect,flags);
    return tex_LockRect(s,0,r,rect,flags);
}
static long STDCALL sfc_UnlockRect(void*s){ (void)s; return 0; }
static long STDCALL sfc_GetDC(void*s,void**dc){ (void)s; if(dc)*dc=0; return 0; }
static long STDCALL sfc_ReleaseDC(void*s,void*dc){ (void)s;(void)dc; return 0; }
static void *g_surface_vtbl[17]={(void*)res_QueryInterface,(void*)res_AddRef,(void*)res_Release,
    (void*)res_GetDevice,(void*)res_SetPrivateData,(void*)res_GetPrivateData,(void*)res_FreePrivateData,
    (void*)res_SetPriority,(void*)res_GetPriority,(void*)res_PreLoad,(void*)res_GetType,
    (void*)sfc_GetContainer,(void*)sfc_GetDesc,(void*)sfc_LockRect,(void*)sfc_UnlockRect,
    (void*)sfc_GetDC,(void*)sfc_ReleaseDC};
static D3DOBJ *g_backbuf=0;
static D3DOBJ *d3d9_surface(void){
    if(!g_backbuf){
        g_backbuf=d3d9_new(g_surface_vtbl,0x20);
        if(!g_backbuf)return 0;
        g_backbuf->pad[0]=g_win_w;g_backbuf->pad[1]=g_win_h;
        g_backbuf->pad[2]=1;g_backbuf->pad[3]=22;
    }
    res_AddRef(g_backbuf);
    return g_backbuf;
}
static long STDCALL dev_GetBackBuffer(void*s,u32 swap,u32 bb,u32 type,void**out){
    (void)s;(void)swap;(void)bb;(void)type;
    if(out)*out=d3d9_surface();
    return 0;
}
static long STDCALL dev_GetRenderTarget(void*s,u32 i,void**out){
    if(!out)return 0x8876086c;
    if(i){*out=0;return 0x88760866;}
    if(color_surface){res_AddRef(color_surface);*out=color_surface;}
    else *out=d3d9_surface();
    return 0;
}
static long STDCALL dev_GetDepthStencilSurface(void*s,void**out){
    if(!out)return 0x8876086c;
    *out=depth_surface;
    if(!*out)return 0x88760866;
    res_AddRef(*out);
    return 0;
}

/* IDirect3DTexture9 */
static u32 STDCALL tex_GetLevelCount(void*s){
    D3DOBJ *t=s;
    u32 n=1,size=t->pad[0]|t->pad[1];
    while(size>1&&n<16){size>>=1;n++;}
    return t->pad[2]&&t->pad[2]<n?t->pad[2]:n;
}
static long STDCALL tex_GetLevelDesc(void*s,u32 lvl,void*d){
    if(!d||lvl>=tex_GetLevelCount(s))return 0x8876086c;
    D3DOBJ *t=s;
    u32 *q=d;
    memset_(q,0,32);
    q[0]=t->pad[3];q[1]=1;q[2]=t->pad[4];q[3]=t->pool;
    q[6]=t->pad[0]>>lvl;q[7]=t->pad[1]>>lvl;
    if(!q[6])q[6]=1;
    if(!q[7])q[7]=1;
    return 0;
}
static long STDCALL tex_GetSurfaceLevel(void*s,u32 lvl,void**out){
    if(!out||lvl>=tex_GetLevelCount(s))return 0x8876086c;
    D3DOBJ *view=d3d9_new(g_surface_vtbl,0x21);
    *out=view;
    if(!view)return 0x8007000e;
    res_AddRef(s);
    view->pad[0]=(u32)s;view->pad[1]=lvl;
    return 0;
}
static long STDCALL tex_LockRect(void*s,u32 lvl,void*r,void*rect,u32 flags){
    D3DOBJ *t=s;
    if(!r||lvl>=tex_GetLevelCount(s))return 0x8876086c;
    u32 w=t->pad[0]>>lvl,h=t->pad[1]>>lvl,f=t->pad[3];
    if(!w)w=1;
    if(!h)h=1;
    if(w>16384||h>16384)return 0x8876086c;
    u32 block=1,bytes=4;
    if(f==20)bytes=3;
    if(f==28||f==50||f==41)bytes=1;
    if((f>=23&&f<=26)||f==29||f==30||f==51||f==60||f==81||f==111)bytes=2;
    if(f==36||f==110||f==113||f==115)bytes=8;
    if(f==116)bytes=16;
    if(f>=0x31545844 && f<=0x35545844 && (f&0xffffff)==0x545844){
        block=4;bytes=f==0x31545844?8:16;
    }
    u32 x=0,y=0;
    if(rect){
        u32 *box=rect;
        if(box[0]>=box[2]||box[1]>=box[3]||box[2]>w||box[3]>h)return 0x8876086c;
        x=box[0]/block;y=box[1]/block;
    }
    u32 pitch=((w+block-1)/block)*bytes;
    u8 *base=resource_map(&t->levels[lvl],pitch*((h+block-1)/block));
    if(!base)return 0x8007000e;
    if(!(flags&0x10))t->uploaded=0; /* D3DLOCK_READONLY */
    u32 *q=r;
    q[0]=pitch;q[1]=(u32)(base+y*pitch+x*bytes);
    return 0;
}
static long STDCALL tex_UnlockRect(void*s,u32 lvl){ (void)s;(void)lvl; return 0; }
static long STDCALL tex_AddDirtyRect(void*s,void*r){ (void)s;(void)r; return 0; }
static long STDCALL tex_SetLOD(void*s,u32 l){ (void)s;(void)l; return 0; }
static u32  STDCALL tex_GetLOD(void*s){ (void)s; return 0; }

static long STDCALL tex_SetAutoGenFilterType(void*s,u32 t){ (void)s;(void)t; return 0; }
static u32  STDCALL tex_GetAutoGenFilterType(void*s){ (void)s; return 1; }
static void STDCALL tex_GenerateMipSubLevels(void*s){ (void)s; }
static void *g_texture_vtbl[22]={(void*)res_QueryInterface,(void*)res_AddRef,(void*)res_Release,
    (void*)res_GetDevice,(void*)res_SetPrivateData,(void*)res_GetPrivateData,(void*)res_FreePrivateData,
    (void*)res_SetPriority,(void*)res_GetPriority,(void*)res_PreLoad,(void*)res_GetType,
    (void*)tex_SetLOD,(void*)tex_GetLOD,(void*)tex_GetLevelCount,(void*)tex_SetAutoGenFilterType,
    (void*)tex_GetAutoGenFilterType,(void*)tex_GenerateMipSubLevels,(void*)tex_GetLevelDesc,
    (void*)tex_GetSurfaceLevel,(void*)tex_LockRect,(void*)tex_UnlockRect,(void*)tex_AddDirtyRect};

/* IDirect3DVertexBuffer9 / IDirect3DIndexBuffer9 */
static long STDCALL vb_Lock(void*s,u32 off,u32 size,void**out,u32 flags){
    D3DOBJ *o=s;
    u32 len=o->pad[0];
    if(!out||off>len||size>len-off)return 0x8876086c;
    u8 *base=resource_map(o->levels,len);
    *out=base?base+off:0;
    return base?0:0x8007000e;
}
static long STDCALL vb_Unlock(void*s){ return 0; }
static long STDCALL vb_GetDesc(void*s,void*d){
    D3DOBJ *o=s;
    u32 *q=d;
    if(!d)return 0x8876086c;
    q[0]=o->pad[1]; q[1]=o->kind==0x11?6:7; q[2]=o->pad[2];
    q[3]=o->pad[3]; q[4]=o->pad[0];
    if(o->kind==0x11)q[5]=o->pad[4];
    return 0;
}
static void *g_vb_vtbl[14]={(void*)res_QueryInterface,(void*)res_AddRef,(void*)res_Release,
    (void*)res_GetDevice,(void*)res_SetPrivateData,(void*)res_GetPrivateData,(void*)res_FreePrivateData,
    (void*)res_SetPriority,(void*)res_GetPriority,(void*)res_PreLoad,(void*)res_GetType,
    (void*)vb_Lock,(void*)vb_Unlock,(void*)vb_GetDesc};
static void *g_ib_vtbl[14]={(void*)res_QueryInterface,(void*)res_AddRef,(void*)res_Release,
    (void*)res_GetDevice,(void*)res_SetPrivateData,(void*)res_GetPrivateData,(void*)res_FreePrivateData,
    (void*)res_SetPriority,(void*)res_GetPriority,(void*)res_PreLoad,(void*)res_GetType,
    (void*)vb_Lock,(void*)vb_Unlock,(void*)vb_GetDesc};

static D3DOBJ *d3d9_make_texture(u32 kind){
    return d3d9_new(g_texture_vtbl,kind);
}
static long STDCALL dev_CreateTexture(void*s,u32 w,u32 h,u32 levels,u32 usage,u32 fmt,u32 pool,void**out,void*shared){
    (void)s;(void)levels;(void)usage;(void)fmt;(void)pool;(void)shared;
    D3DOBJ*t=d3d9_make_texture(0x30);
    if(t){ t->pad[0]=w; t->pad[1]=h; t->pad[2]=levels; t->pad[3]=fmt;t->pad[4]=usage;t->pool=pool; }
    if(out)*out=t;
    return t?0:-1;
}
static long STDCALL dev_CreateVertexBuffer(void*s,u32 len,u32 usage,u32 fvf,u32 pool,void**out,void*shared){
    (void)s;(void)usage;(void)fvf;(void)pool;(void)shared;
    D3DOBJ*v=d3d9_new(g_vb_vtbl,0x11);
    if(!v)return 0x8007000e;
    u32 desc[]={len,100,usage,pool,fvf};
    memcpy_(v->pad,desc,sizeof(desc));
    if(out)*out=v;
    return v?0:-1;
}
static long STDCALL dev_CreateIndexBuffer(void*s,u32 len,u32 usage,u32 fmt,u32 pool,void**out,void*shared){
    (void)s;(void)usage;(void)fmt;(void)pool;(void)shared;
    D3DOBJ*v=d3d9_new(g_ib_vtbl,0x12);
    if(!v)return 0x8007000e;
    u32 desc[]={len,fmt,usage,pool,0};
    memcpy_(v->pad,desc,sizeof(desc));
    if(out)*out=v;
    return v?0:-1;
}

/* IDirect3DVertexDeclaration9 / shader handles */
static long STDCALL vdecl_GetDeclaration(void*s,void*e,u32*n){
    (void)s;(void)e; if(n)*n=0; return 0;
}
static void *g_vdecl_vtbl[5]={(void*)res_QueryInterface,(void*)res_AddRef,(void*)res_Release,
    (void*)res_GetDevice,(void*)vdecl_GetDeclaration};
static u32 g_vs_next=0x1001, g_ps_next=0x2001, g_vs_cur=0, g_ps_cur=0;
static long STDCALL dev_CreateVertexDeclaration(void*s,const void*e,void**out){
    (void)s;(void)e;
    D3DOBJ*v=d3d9_new(g_vdecl_vtbl,0x13);
    if(v&&e){
        const u16 *a=e;
        u32 n=0;
        while(n<16&&a[n*4]!=255)n++;
        v->pad[0]=n;
        v->pad[1]=(u32)xalloc(8*(n+1));
        memcpy_((void*)v->pad[1],e,8*n);
    }
    if(out)*out=v; return v?0:-1;
}
static long STDCALL dev_CreateVertexShader(void*s,const void*fn,void**out){
    (void)s;(void)fn; if(out)*(u32*)out=g_vs_next++; return 0;
}
static long STDCALL dev_CreatePixelShader(void*s,const void*fn,void**out){
    (void)s;(void)fn; if(out)*(u32*)out=g_ps_next++; return 0;
}
static long STDCALL dev_SetVertexShader(void*s,u32 h){ (void)s; g_vs_cur=h; return 0; }
static long STDCALL dev_GetVertexShader(void*s,u32*out){ (void)s; if(out)*out=g_vs_cur; return 0; }
static long STDCALL dev_SetPixelShader(void*s,u32 h){ (void)s; g_ps_cur=h; return 0; }
static long STDCALL dev_GetPixelShader(void*s,u32*out){ (void)s; if(out)*out=g_ps_cur; return 0; }
static long STDCALL dev_SetVertexDeclaration(void*s,void*d){ (void)s; g_vdecl_cur=(u32)d; return 0; }
static long STDCALL dev_GetVertexDeclaration(void*s,void**out){ (void)s; if(out)*out=(void*)g_vdecl_cur; return 0; }

static long STDCALL dev_CreateRenderTarget(void*s,u32 w,u32 h,u32 fmt,u32 ms,u32 q,u32 disc,void**out,void*sh){
    if(!out||!w||!h)return 0x8876086c;
    D3DOBJ *t=d3d9_new(g_surface_vtbl,0x22);
    *out=t;
    if(!t)return 0x8007000e;
    t->pad[0]=w;t->pad[1]=h;t->pad[2]=1;t->pad[3]=fmt;
    t->pad[4]=1;
    return 0;
}
static long STDCALL dev_CreateDepth(void*s,u32 w,u32 h,u32 fmt,u32 ms,u32 q,u32 discard,void**out,void*sh){
    long hr=dev_CreateRenderTarget(s,w,h,fmt,ms,q,discard,out,sh);
    if(!hr)SELF(*out)->pad[4]=2;
    return hr;
}
static long STDCALL dev_CreateOffscreenPlainSurface(void*s,u32 w,u32 h,u32 fmt,u32 pool,void**out,void*sh){
    return dev_CreateRenderTarget(s,w,h,fmt,0,0,0,out,sh);
}

/* IDirect3DDevice9 bits we need to answer sanely */
static long STDCALL dev_GetDeviceCaps(void*s,void*caps){ (void)s; if(caps) fill_caps((u32*)caps); return 0; }
static long STDCALL dev_GetDisplayMode(void*s,u32 sc,void*dm){ (void)s;(void)sc; if(dm) fill_display_mode((u32*)dm,g_win_w,g_win_h); return 0; }
static long STDCALL dev_GetCreationParameters(void*s,void*p){
    (void)s;
    if(p){ u32*q=p; q[0]=0; q[1]=1; q[2]=g_hwnd; q[3]=0x40; }
    return 0;
}
static long STDCALL dev_GetDirect3D(void*s,void**out){ (void)s; if(out)*out=&g_d3d9_obj; return 0; }
static u32  STDCALL dev_GetAvailableTextureMem(void*s){ (void)s; return 0x0f000000; }
static long STDCALL dev_TestCooperativeLevel(void*s){ (void)s; return 0; }
/* Driver 1.04 can enter Shift directly during a level load. The camera
 * constructor (0x7baa20) uses 7 for its uninitialized levels. In this
 * path the engine records low altitude (2) but settles at 7 instead,
 * leaving only the distant terrain visible and no selectable vehicles.
 * Leave the initial load, normal zoom transitions and driving untouched. */
typedef struct {
    u32 vtable,owner;
    u8 active,pad[3];
    u32 flags[2],current,target,previous;
    float level;
    u32 last;
    float progress;
} ShiftCamera;
static int recover_shift(ShiftCamera *cam){
    if(!cam || cam->vtable!=0xe2e038 || !cam->owner || cam->active!=1 ||
       cam->current!=7 || cam->target!=7 || cam->previous!=2 ||
       cam->level!=7.0f || cam->last!=7 || cam->progress!=1.0f)return 0;
    cam->current=cam->target=cam->previous;
    cam->level=(float)cam->previous;
    return 1;
}
static void check_shift_camera(void){
    /* Same player-zero lookup as getTargetZapLevel (0x65f0a0). */
    u8 *world=*(u8**)0xfe7228;
    if(!world)return;
    u8 *controller=*(u8**)(world+0x678);
    if(controller && recover_shift((ShiftCamera*)(controller+0x39c)))
        putstr("[world] restored low Shift camera after aerial load\n");
}
static long STDCALL dev_Present(void*s,void*a,void*b,u32 c,void*d){ (void)s;(void)a;(void)b;(void)c;(void)d; 
    frame_number++;flip();
    check_shift_camera();
    if(frame_number%300==1){
        putstr("[d3d9] Present count=");putdec(frame_number);
        putstr(" cumulative draws=");putdec(draw_calls);putstr("\n");
    }
    return 0;
}
static long STDCALL dev_BeginScene(void*s){ (void)s; return 0; }
static long STDCALL dev_EndScene(void*s){ (void)s; return 0; }
static long STDCALL dev_Clear(void*s,u32 a,void*b,u32 c,u32 d,float e,u32 f){ (void)s;(void)a;(void)b;if(graphics){ClearState msg={c,e,f};send_header(CLEAR,d,sizeof(msg));send_bytes(&msg,sizeof(msg));} return 0; }
static long STDCALL dev_Reset(void*s,void*p){ (void)s;(void)p; return 0; }

EXPORT(Direct3DCreate9,void*)(u32 sdk){
    (void)sdk;
    putstr("[d3d9] Direct3DCreate9\n");
    if(!g_d3d9_obj.vt){
        g_d3d9_vtbl[4]=(void*)d3d9_GetAdapterCount;
        g_d3d9_vtbl[5]=(void*)d3d9_GetAdapterIdentifier;
        g_d3d9_vtbl[6]=(void*)d3d9_GetAdapterModeCount;
        g_d3d9_vtbl[7]=(void*)d3d9_EnumAdapterModes;
        g_d3d9_vtbl[8]=(void*)d3d9_GetAdapterDisplayMode;
        g_d3d9_vtbl[9]=(void*)d3d9_CheckDeviceType;
        g_d3d9_vtbl[10]=(void*)d3d9_CheckDeviceFormat;
        g_d3d9_vtbl[11]=(void*)d3d9_CheckDeviceMultiSampleType;
        g_d3d9_vtbl[12]=(void*)d3d9_CheckDepthStencilMatch;
        /* this game's IDirect3D9 vtable is shifted one slot from the SDK
         * header: GetDeviceCaps is at 14, not 13.  Verified from the call at
         * 0xbb0394 which passes (this, Adapter=0, DevType=1, pCaps). */
        g_d3d9_vtbl[14]=(void*)d3d9_GetDeviceCaps;
        g_d3d9_vtbl[15]=(void*)d3d9_GetAdapterMonitor;
        g_d3d9_vtbl[16]=(void*)d3d9_CreateDevice;
        g_d3d9_obj.vt=g_d3d9_vtbl; g_d3d9_obj.ref=1; g_d3d9_obj.kind=0;
    }
    return &g_d3d9_obj;
}
EXPORT(D3DPERF_BeginEvent,int)(u32 c,const char*n){ (void)c;(void)n; return 0; }
EXPORT(D3DPERF_EndEvent,int)(void){ return 0; }
EXPORT(D3DXCreateTexture,long)(void*d,u32 w,u32 h,u32 m,u32 u,u32 f,u32 p,void**o){ (void)d;(void)u;(void)f;(void)p; D3DOBJ*t=d3d9_make_texture(0x30); if(t){t->pad[0]=w;t->pad[1]=h;t->pad[2]=m;t->pad[3]=f;t->pad[4]=u;t->pool=p;} if(o)*o=t; return t?0:-1; }
/* Preserve DDS face/mip order. The source buffer belongs to the streaming
 * system and can be reused before the first draw. */
static long dds_texture(u32 kind,const u32 *data,u32 bytes,void **out){
    if(!out)return 0x8876086c;
    *out=0;
    if(!data||bytes<128||bytes>(128u<<20)||data[0]!=0x20534444||
       data[1]!=124||data[19]!=32||!data[3]||!data[4])return 0x8876086c;
    D3DOBJ *t=d3d9_make_texture(kind);
    if(!t)return 0x8007000e;
    if(!resource_map(t->levels,bytes)){res_Release(t);return 0x8007000e;}
    memcpy_(t->levels->data,data,bytes);
    t->pad[0]=data[4];t->pad[1]=data[3];t->pad[2]=data[7]?data[7]:1;t->pad[3]=data[21];
    *out=t;
    return 0;
}
EXPORT(D3DXCreateCubeTextureFromFileInMemoryEx,long)(void*a,void*b,u32 c,u32 sz,u32 m,u32 u,u32 f,u32 p,u32 fl,u32 mf,u32 ck,void*i,void*pal,void**o){
    return dds_texture(0x31,b,c,o);
}
EXPORT(D3DXCreateVolumeTextureFromFileInMemoryEx,long)(void*a,void*b,u32 c,u32 w,u32 h,u32 d,u32 m,u32 u,u32 f,u32 p,u32 fl,u32 mf,u32 ck,void*i,void*pal,void**o){
    return dds_texture(0x32,b,c,o);
}
EXPORT(D3DXSaveSurfaceToFileA,long)(const char*fn,u32 ty,void*s,void*pal,void*r){ (void)fn;(void)ty;(void)s;(void)pal;(void)r; return 0; }

/* USER32 publishes a virtual HWND for the renderer’s SDL window. */
static u32 g_hinst=0x00400000;

EXPORT(RegisterClassA,u16)(const void*wc){ if(wc)wndproc=((u32*)wc)[1]; putstr("[user32] RegisterClassA\n"); return 0xc0de; }
EXPORT(RegisterClassW,u16)(const void*wc){ (void)wc; return 0xc0de; }
EXPORT(UnregisterClassA,int)(const char*n,u32 h){ (void)n;(void)h; return 1; }
EXPORT(CreateWindowExA,u32)(u32 ex,const char*cls,const char*title,u32 style,int x,int y,int w,int h,u32 parent,u32 menu,u32 inst,void*prm){
    (void)ex;(void)cls;(void)title;(void)style;(void)x;(void)y;(void)parent;(void)menu;(void)inst;(void)prm;
    if(w>0) g_win_w=w; if(h>0) g_win_h=h;
    putstr("[user32] CreateWindowExA "); putdec(g_win_w); putstr("x"); putdec(g_win_h); putstr(" ra=0x"); puthex((u32)__builtin_return_address(0)); putstr("\n");
    return g_hwnd;
}
EXPORT(DestroyWindow,int)(u32 h){ (void)h; return 1; }
EXPORT(ShowWindow,int)(u32 h,int cmd){ (void)h;(void)cmd; return 1; }
EXPORT(UpdateWindow,int)(u32 h){ (void)h; return 1; }
EXPORT(SetForegroundWindow,int)(u32 h){ (void)h; return 1; }
EXPORT(BringWindowToTop,int)(u32 h){ (void)h; return 1; }
EXPORT(GetActiveWindow,u32)(void){ return g_hwnd; }
EXPORT(GetForegroundWindow,u32)(void){ return g_hwnd; }
EXPORT(GetDesktopWindow,u32)(void){ return 0x00010000; }
EXPORT(GetParent,u32)(u32 h){ (void)h; return 0; }
EXPORT(GetProcessWindowStation,u32)(void){ return 0x00012345; }
EXPORT(GetUserObjectInformationW,int)(u32 o,int i,void*p,u32 n,u32*need){ (void)o;(void)i;(void)p;(void)n; if(need)*need=0; return 0; }
EXPORT(SetWindowLongA,u32)(u32 h,int i,long v){ (void)h;(void)i;(void)v; return 0; }
EXPORT(GetWindowLongA,long)(u32 h,int i){ (void)h;(void)i; return 0; }
EXPORT(SetWindowPos,int)(u32 h,u32 after,int x,int y,int cx,int cy,u32 fl){
    (void)h;(void)after;(void)x;(void)y;(void)fl;
    if(cx>0) g_win_w=cx; if(cy>0) g_win_h=cy; return 1;
}
EXPORT(GetClientRect,int)(u32 h,void*pr){ (void)h; if(pr){ int*r=pr; r[0]=0; r[1]=0; r[2]=g_win_w; r[3]=g_win_h; } return 1; }
EXPORT(GetWindowRect,int)(u32 h,void*pr){ (void)h; if(pr){ int*r=pr; r[0]=0; r[1]=0; r[2]=g_win_w; r[3]=g_win_h; } return 1; }
EXPORT(ClientToScreen,int)(u32 h,void*p){ (void)h;(void)p; return 1; }
EXPORT(ScreenToClient,int)(u32 h,void*p){ (void)h;(void)p; return 1; }
EXPORT(SetRect,int)(void*pr,int l,int t,int r,int b){ if(pr){ int*q=pr; q[0]=l;q[1]=t;q[2]=r;q[3]=b; } return 1; }
EXPORT(AdjustWindowRect,int)(void*pr,u32 style,int menu){
    (void)menu;
    if(!pr) return 0;
    int*r=pr;
    if(style & 0x00C00000u){ r[1]-=31; r[3]+=31; }              /* WS_CAPTION */
    if(style & (0x00040000u|0x00800000u)){ r[0]-=8; r[2]+=8; r[3]+=8; } /* frame */
    return 1;
}
EXPORT(GetSystemMetrics,int)(int i){
    switch(i){
    case 0: case 78: return 1280;   /* SM_CXSCREEN / SM_CXVIRTUALSCREEN */
    case 1: case 79: return 720;   /* SM_CYSCREEN / SM_CYVIRTUALSCREEN */
    case 4: return 4;               /* SM_CYCAPTION-ish */
    case 32: return 4;              /* SM_CXFRAME */
    case 33: return 4;              /* SM_CYFRAME */
    case 43: case 44: return 8;     /* SM_CXICONSPACING etc. */
    default: return 1;
    }
}
EXPORT(MonitorFromRect,u32)(const void*r,u32 flags){ (void)r;(void)flags; return 1; }
EXPORT(GetMonitorInfoA,int)(u32 mon,void*mi){
    (void)mon;
    if(!mi) return 0;
    u32*p=mi;
    p[0]=40;                        /* cbSize (MONITORINFO) */
    int*r=(int*)(p+1);
    r[0]=0; r[1]=0; r[2]=1280; r[3]=720;    /* rcMonitor */
    r[4]=0; r[5]=0; r[6]=1280; r[7]=720;    /* rcWork */
    p[9]=1;                         /* MONITORINFOF_PRIMARY */
    return 1;
}
EXPORT(LoadIconA,u32)(u32 inst,const char*n){ (void)inst;(void)n; return 0x00010002; }
EXPORT(SetCursor,u32)(u32 c){ (void)c; return 0; }
EXPORT(ClipCursor,int)(const void*r){ (void)r; return 1; }
EXPORT(GetCursorPos,int)(void*p){ if(!p)return 0;memcpy_(p,keys.cursor,8);return 1; }
EXPORT(GetAsyncKeyState,int)(int vk){return (u32)vk<256&&keys.vk[vk]?-32768:0;}
EXPORT(GetKeyboardState,int)(u8*p){
    if(!p)return 0;
    for(int i=0;i<256;i++)p[i]=keys.vk[i]?128:0;
    return 1;
}
EXPORT(GetKeyboardLayoutList,int)(int n,void*l){ (void)n;(void)l; return 0; }
EXPORT(CharLowerBuffW,u32)(u16*b,u32 n){ (void)b; return n; }
EXPORT(CharUpperBuffW,u32)(u16*b,u32 n){ (void)b; return n; }
EXPORT(PostQuitMessage,void)(int c){ (void)c; putstr("[user32] PostQuitMessage\n"); }
EXPORT(DefWindowProcA,long)(u32 h,u32 m,u32 w,long l){ (void)h;(void)m;(void)w;(void)l; return 0; }
EXPORT(DispatchMessageA,long)(const u32*m){
    if(!m||!wndproc)return 0;
    long (STDCALL *proc)(u32,u32,u32,u32)=(void*)wndproc;
    return proc(m[0],m[1],m[2],m[3]);
}
EXPORT(TranslateMessage,int)(const u32*m){
    if(m&&m[1]==0x100&&(m[2]==13||m[2]==8||m[2]==32||(m[2]>=48&&m[2]<=90)))
        push_msg(0x102,m[2],m[3]);
    return 1;
}
EXPORT(PeekMessageA,int)(void*m,u32 h,u32 mn,u32 mx,u32 rm){
    if(!m||msg_head==msg_tail)return 0;
    u32 *p=msg_queue[msg_head&255];
    if((mn||mx)&&(p[1]<mn||p[1]>mx))return 0;
    memcpy_(m,p,28);
    if(rm&1)msg_head++;
    return 1;
}
EXPORT(GetMessageA,int)(void*m,u32 h,u32 mn,u32 mx){return PeekMessageA(m,h,mn,mx,1);}


/* ---- Reimplement DF Engine ---- */
static u32 STDCALL df_QI(void*s,void*r,void**o){ (void)s;(void)r; if(o)*o=s; return 0; }
static u32 STDCALL df_AR(void*s){ (void)s; return 1; }
static u32 STDCALL df_REL(void*s){ (void)s; return 0; }
static u32 STDCALL df_Init(void*s,u32 ver,void*prm){ (void)s;(void)ver;(void)prm; return 0x80004005u; /* E_FAIL: disable DFEngine cleanly */ }
static u32 STDCALL df_ret8(void*s,void*a){ (void)s;(void)a; return 0; }
static u32 STDCALL df_ret12(void*s,u32 a,u32 b){ (void)s;(void)a;(void)b; return 0; }
static void *g_df_vtbl[32];
static u32 g_df_eng[16];
EXPORT(GetDFEngine,void*)(void){
    putstr("[dfengine] GetDFEngine\n");
    if(!g_df_vtbl[0]){
        for(int i=0;i<32;i++) g_df_vtbl[i]=(void*)df_ret8;
        g_df_vtbl[0]=(void*)df_QI;
        g_df_vtbl[1]=(void*)df_Init;  /* +0x04: 3 args (this, ver, params) */
        g_df_vtbl[2]=(void*)df_REL;   /* +0x08: 1 arg (this) */
        g_df_vtbl[9]=(void*)df_ret8;  /* +0x24: 2 args */
        g_df_vtbl[21]=(void*)df_ret12;/* +0x54: 3 args */
        (void)df_AR;
        g_df_eng[0]=(u32)g_df_vtbl;
    }
    return g_df_eng;
}

/* ---- Strip Uplay DRM ---- */
EXPORT(OrbitClient_ctor,void*)(void*s){ (void)s; return s?s:(void*)xalloc(64); }
EXPORT(OrbitClient_dtor,void)(void*s){ (void)s; }
EXPORT(OrbitClient_StartLauncher,int)(void*s,u32 a,u32 b,const char*c,const char*d){ (void)s;(void)a;(void)b;(void)c;(void)d; return 1; }
EXPORT(OrbitClient_Update,void)(void*s){ (void)s; }
EXPORT(OrbitClient_GetInstallationErrorString,const void*)(void*s,const char*x){ (void)s;(void)x; static const u16 z=0; return &z; }
EXPORT(OrbitClient_GetInstallationErrorNum,u32)(void*s){ (void)s; return 0; }
EXPORT(OrbitClient_GetLoginDetails,void)(void*s,u32 r,void*l){ (void)s;(void)r;(void)l; }
EXPORT(OrbitClient_GetRequestUniqueId,u32)(void*s){ (void)s; static u32 n=1; return n++; }
EXPORT(OrbitClient_GetSavegameList,void)(void*s,u32 r,void*l,u32 e){ (void)s;(void)r;(void)l;(void)e; }
EXPORT(OrbitClient_RemoveSavegame,void)(void*s,u32 r,void*l,u32 a,u32 b){ (void)s;(void)r;(void)l;(void)a;(void)b; }
EXPORT(SavegameInfo_GetSize,u32)(void*s){ (void)s; return 0; }
EXPORT(SavegameInfo_GetSavegameId,u32)(void*s){ (void)s; return 0; }
EXPORT(SavegameInfo_GetProductId,u32)(void*s){ (void)s; return 0; }
EXPORT(SavegameInfo_GetName,const void*)(void*s){ (void)s; static const u16 z=0; return &z; }

/* ---- Replace Bink Video ---- */
#include "movies.inc"
EXPORT(BinkCopyToBuffer,void)(void*h,void*d,s32 dp,u32 dh,u32 x,u32 y,u32 fl){ (void)h;(void)x;(void)y;(void)fl; if(d&&dp>0)for(u32 i=0;i<dh;i++)memset_((u8*)d+i*dp,0,dp); }
EXPORT(BinkSetVolume,void)(void*h,u32 t,s32 v){ (void)h;(void)t;(void)v; }
EXPORT(BinkSetSoundOnOff,int)(void*h,s32 o){ ((Movie*)h)->muted=!o;return o; }
EXPORT(BinkSetVideoOnOff,int)(void*h,s32 o){ (void)h;return o; }
EXPORT(BinkSetSoundSystem,void)(void*f,void*p){ (void)f;(void)p; }
EXPORT(BinkSetSoundTrack,void)(u32 a,u32 b){ (void)a;(void)b; }
EXPORT(BinkSetMemory,void)(void*a,void*b){ (void)a;(void)b; }
EXPORT(BinkSetIOSize,void)(u32 z){ (void)z; }
EXPORT(BinkGetRealtime,s32)(Movie*h,void*o,u32 a){ (void)a;
    if(o){
        u32*q=o;memset_(o,0,56);
        q[0]=h->frame;q[1]=h->rate;q[2]=h->div;
        q[11]=q[12]=65536;
    }
    return 1;
}
EXPORT(BinkGetTrackID,u32)(void*h,u32 t){ return t<32?((Movie*)h)->tracks[t]:0; }
EXPORT(BinkGetPlatformInfo,u32)(void*h,void*o){ (void)h;(void)o; return 0; }
EXPORT(BinkGetFrameBuffersInfo,void)(Movie*h,void*o){ u32*q=o;
    q[0]=2;q[1]=h->w;q[2]=h->h;q[3]=(h->w+1)/2;q[4]=(h->h+1)/2;q[5]=0;
    for(int i=0;i<2;i++){
        q[6+i*12]=q[9+i*12]=q[12+i*12]=1;
        q[15+i*12]=(h->video_flags&0x100000)!=0;
    }
}
EXPORT(BinkRegisterFrameBuffers,void)(void*h,void*fb){ ((Movie*)h)->buffers=fb; }
EXPORT(BinkStartAsyncThread,void)(void*h,void*a){ (void)h;(void)a; }
EXPORT(BinkRequestStopAsyncThread,void)(void*h){ (void)h; }
EXPORT(BinkWaitStopAsyncThread,void)(void*h){ (void)h; }
EXPORT(BinkFreeGlobals,void)(void){ }
EXPORT(BinkOpenDirectSound,void*)(void*p){ (void)p; return 0; }
EXPORT(BinkDoFrameAsync,s32)(void*h,u32 a,u32 b){ BinkDoFrame(h);return 1; }
EXPORT(BinkDoFrameAsyncWait,s32)(void*h,s32 a){ (void)h;(void)a; return 1; }

/* ---- Replace XInput ---- */
EXPORT(XInputGetState,u32)(u32 u,void*s){ (void)u; if(s)memset_(s,0,16); return 1167; }
EXPORT(XInputSetState,u32)(u32 u,void*v){ (void)u;(void)v; return 1167; }
EXPORT(XInputGetCapabilities,u32)(u32 u,u32 f,void*c){ (void)u;(void)f; if(c)memset_(c,0,20); return 1167; }
EXPORT(XInputEnable,void)(s32 e){ (void)e; }

#include "com_shims.c"

/* ---- Replace DirectSound (Wwise out) ---- */
EXPORT(DirectSoundCreate,long)(void*g,void**o,void*x){ (void)g;(void)x; if(o)*o=ds_object(); putstr("[dsound] device created\n"); return 0; }
EXPORT(DirectSoundEnumerateA,long)(void*c,void*x){ (void)c;(void)x; return 0; }
EXPORT(DirectSoundEnumerateW,long)(void*c,void*x){ (void)c;(void)x; return 0; }
EXPORT(DirectSoundCaptureCreate,long)(void*g,void**o,void*x){ (void)g;(void)x; if(o)*o=0; return 0x80004005; }

/* ---- Replace DirectInput8 / DirectDraw ---- */
EXPORT(DirectInput8Create,long)(void*h,u32 ver,void*riid,void**out,void*u){ (void)h;(void)ver;(void)riid;(void)u; if(out)*out=di8_object(); putstr("[dinput8] object created\n"); return 0; }
EXPORT(DirectDrawCreateEx,long)(void*g,void**out,void*riid,void*u){ (void)g;(void)riid;(void)u; if(out)*out=dd7_object(); putstr("[ddraw] IDirectDraw7 object created\n"); return 0; }

/* ---------------- KERNEL32 subset (stdcall) ---------------- */
static u32 g_last_error_fallback=0;
EXPORT(GetLastError,u32)(void){
    u8 *t=cur_teb(); return t ? *(u32*)(t+0x34) : g_last_error_fallback;
}
EXPORT(SetLastError,void)(u32 e){
    u8 *t=cur_teb(); if(t) *(u32*)(t+0x34)=e; else g_last_error_fallback=e;
}
EXPORT(GetProcessHeap,u32)(void){ return 0x12340000; }
EXPORT(GetModuleHandleA,u32)(const char*n){ (void)n; return (u32)g_base; }
EXPORT(GetModuleHandleW,u32)(const void*n){ (void)n; return (u32)g_base; }
EXPORT(GetVersion,u32)(void){ return 0x0a280105; }
EXPORT(ExitProcess,void)(u32 c){ putstr("[loader] ExitProcess "); putdec(c); putstr(" from "); puthex((u32)__builtin_return_address(0)); putstr("\n"); sys_exit((int)c); }
EXPORT(GetCurrentProcess,u32)(void){ return 0xffffffff; }
EXPORT(GetCurrentProcessId,u32)(void){ return 1234; }
EXPORT(GetCurrentThread,u32)(void){ return 0xfffffffe; }
EXPORT(GetCurrentThreadId,u32)(void){
    u8 *t=cur_teb(); return t ? *(u32*)(t+0x24) : 1;
}
typedef struct {
    u32 DebugInfo;
    volatile s32 LockCount;
    s32 RecursionCount;
    u32 OwningThread;
    u32 LockSemaphore;
    u32 SpinCount;
} WIN_CS;
EXPORT(InitializeCriticalSection,void)(void*c){
    WIN_CS *cs=(WIN_CS*)c; if(!cs) return;
    cs->DebugInfo=0; cs->LockCount=0; cs->RecursionCount=0; cs->OwningThread=0; cs->LockSemaphore=0; cs->SpinCount=0;
}
EXPORT(InitializeCriticalSectionAndSpinCount,int)(void*c,u32 n){
    InitializeCriticalSection(c); if(c) ((WIN_CS*)c)->SpinCount=n; return 1;
}
EXPORT(EnterCriticalSection,void)(void*c){
    WIN_CS *cs=(WIN_CS*)c; if(!cs) return;
    u32 me=GetCurrentThreadId();
    if(cs->OwningThread==me){ cs->RecursionCount++; return; }
    if(!__sync_bool_compare_and_swap(&cs->LockCount,0,1)){
        while(__sync_lock_test_and_set(&cs->LockCount,2)!=0){
            sys_futex(&cs->LockCount,FUTEX_WAIT,2,0,0,0);
        }
    }
    cs->OwningThread=me;
    cs->RecursionCount=1;
}
EXPORT(TryEnterCriticalSection,int)(void*c){
    WIN_CS *cs=(WIN_CS*)c; if(!cs) return 0;
    u32 me=GetCurrentThreadId();
    if(cs->OwningThread==me){ cs->RecursionCount++; return 1; }
    if(__sync_bool_compare_and_swap(&cs->LockCount,0,1)){
        cs->OwningThread=me;
        cs->RecursionCount=1;
        return 1;
    }
    return 0;
}
EXPORT(LeaveCriticalSection,void)(void*c){
    WIN_CS *cs=(WIN_CS*)c; if(!cs) return;
    if(--cs->RecursionCount>0) return;
    cs->OwningThread=0;
    if(__sync_lock_test_and_set(&cs->LockCount,0)==2){
        sys_futex(&cs->LockCount,FUTEX_WAKE,1,0,0,0);
    }
}
EXPORT(DeleteCriticalSection,void)(void*c){ (void)c; }
EXPORT(SetUnhandledExceptionFilter,u32)(void*f){ (void)f; return 0; }
EXPORT(GetSystemTimeAsFileTime,void)(void*p){ if(p)memset_(p,0,8); }
EXPORT(IsProcessorFeaturePresent,int)(u32 f){ (void)f; return 1; }
EXPORT(EncodePointer,u32)(u32 p){ return p; }
EXPORT(DecodePointer,u32)(u32 p){ return p; }
EXPORT(InterlockedIncrement,u32)(volatile u32*p){ return __sync_add_and_fetch(p,1); }
EXPORT(InterlockedDecrement,u32)(volatile u32*p){ return __sync_sub_and_fetch(p,1); }
EXPORT(InterlockedExchange,u32)(volatile u32*p,u32 v){ return __sync_lock_test_and_set(p,v); }
EXPORT(InterlockedCompareExchange,u32)(volatile u32*p,u32 exch,u32 cmp){ return __sync_val_compare_and_swap(p,cmp,exch); }
static volatile u32 g_tls_next=2;
static u32 g_tls[64];
EXPORT(TlsAlloc,u32)(void){ u32 i=__sync_fetch_and_add(&g_tls_next,1); return i<64?i:0xFFFFFFFFu; }
EXPORT(TlsFree,int)(u32 i){ (void)i; return 1; }
EXPORT(TlsGetValue,u32)(u32 i){
    if(i>=64) return 0;
    u8 *t=cur_teb();
    return t ? *(u32*)(t+0xE10+i*4) : g_tls[i];
}
EXPORT(TlsSetValue,int)(u32 i,u32 v){
    if(i>=64) return 0;
    u8 *t=cur_teb();
    if(t) *(u32*)(t+0xE10+i*4)=v; else g_tls[i]=v;
    return 1;
}
EXPORT(VirtualAlloc,u32)(u32 a,u32 sz,u32 t,u32 p){ (void)a;(void)t;(void)p; return (u32)xalloc(sz); }
EXPORT(VirtualFree,int)(u32 a,u32 sz,u32 t){ (void)a;(void)sz;(void)t; return 1; }
EXPORT(VirtualProtect,int)(u32 a,u32 sz,u32 np,u32*op){ (void)a;(void)sz;(void)np; if(op)*op=PROT_R|PROT_W|PROT_X; return 1; }
EXPORT(HeapCreate,u32)(u32 f,u32 a,u32 b){ (void)f;(void)a;(void)b; return 0x12340000; }
EXPORT(HeapDestroy,int)(u32 h){ (void)h; return 1; }
/* Real block sizes matter: the game's realloc() memcpy's HeapSize(old) bytes,
 * so a made-up size corrupts every block allocated after it. */
typedef struct { u32 size; u32 pad[3]; } ALC_HDR;   /* 16 bytes keeps 16-align */
static void *heap_alloc(u32 sz,u32 flags){
    u32 n=sz?sz:1;
    ALC_HDR*h=(ALC_HDR*)xalloc(16+n);
    if(!h) return 0;
    h->size=n;
    void*r=(u8*)h+16;
    if(flags&8u) memset_(r,0,n);                    /* HEAP_ZERO_MEMORY */
    return r;
}
static u32 heap_size(void*p){ return p?((ALC_HDR*)p)[-1].size:0; }
EXPORT(HeapAlloc,u32)(u32 h,u32 f,u32 sz){ (void)h; return (u32)heap_alloc(sz,f); }
EXPORT(HeapFree,int)(u32 h,u32 f,u32 p){ (void)h;(void)f;(void)p; return 1; }
EXPORT(HeapSize,u32)(u32 h,u32 f,u32 p){ (void)h;(void)f; return heap_size((void*)p); }
EXPORT(HeapReAlloc,u32)(u32 h,u32 f,u32 p,u32 sz){
    (void)h;
    if(!p) return (u32)heap_alloc(sz,f);
    if(!sz) return 0;
    u32 old=heap_size((void*)p); void*n=heap_alloc(sz,f);
    if(!n) return 0;
    memcpy_(n,(void*)p,old<sz?old:sz);
    return (u32)n;
}
EXPORT(HeapSetInformation,int)(u32 h,u32 c,void*p,u32 s){ (void)h;(void)c;(void)p;(void)s; return 1; }
EXPORT(GetStartupInfoA,void)(void*p){ if(p)memset_(p,0,68); }
/* Driver.exe scans lpCmdLine for "-offline"; when present it skips the whole
 * Uplay/OrbitClient online path and boots straight into the game. */
static const char g_cmdline_a[]="Driver.exe -offline";
static u16 g_cmdline_w[160];
static const u16 *cmdline_w(void){
    u32 i=0; for(;g_cmdline_a[i]&&i<159;i++) g_cmdline_w[i]=(u8)g_cmdline_a[i];
    g_cmdline_w[i]=0; return g_cmdline_w;
}
EXPORT(GetCommandLineA,u32)(void){ return (u32)g_cmdline_a; }
EXPORT(GetCommandLineW,u32)(void){ return (u32)cmdline_w(); }
EXPORT(GetModuleFileNameA,u32)(u32 m,char*b,u32 n){ (void)m; const char*s=".\\Driver.exe"; u32 i=0; if(b){for(;s[i]&&i+1<n;i++)b[i]=s[i]; b[i]=0;} return i; }
EXPORT(FreeLibrary,int)(u32 h){ (void)h; return 1; }
EXPORT(FlushInstructionCache,int)(u32 p,void*a,u32 s){ (void)p;(void)a;(void)s; return 1; }
static const char g_env_a[] = "PATH=.\0TEMP=.\0TMP=.\0\0";
static u16 g_env_w[64];
EXPORT(GetEnvironmentStrings,u32)(void){
    putstr("[env] GetEnvironmentStrings\n");
    return (u32)g_env_a;
}
EXPORT(GetEnvironmentStringsW,u32)(void){
    putstr("[env] GetEnvironmentStringsW\n");
    u32 i; for(i=0;i<sizeof g_env_w-1 && (i==0 || g_env_a[i-1] || g_env_a[i]); i++) g_env_w[i]=(u8)g_env_a[i];
    return (u32)g_env_w;
}
EXPORT(GetEnvironmentVariableA,u32)(const char*n,char*b,u32 sz){
    if(!n) return 0;
    for(u32 i=0;i<sizeof g_env_a-1;){
        const char*k=g_env_a+i; u32 kl=0; while(k[kl]&&k[kl]!='=')kl++;
        if(kl && k[kl]=='='){ u32 m=0; while(m<kl && n[m] && n[m]==k[m])m++;
            if(m==kl && !n[m]){ const char*v=k+kl+1; u32 vl=0; while(v[vl])vl++;
                if(b && sz>vl) for(u32 j=0;j<=vl;j++) b[j]=v[j];
                return vl+1; } }
        while(g_env_a[i]) i++; i++;
    }
    return 0;
}
EXPORT(GetEnvironmentVariableW,u32)(const u16*n,u16*b,u32 sz){
    char na[128]={0}, va[512]={0}; u32 i=0; if(n) for(;n[i]&&i<127;i++) na[i]=(char)n[i];
    u32 r=GetEnvironmentVariableA(na,va,sizeof va);
    if(b&&sz) { u32 j=0; for(;va[j]&&j+1<sz;j++) b[j]=(u8)va[j]; b[j]=0; }
    return r;
}
EXPORT(FreeEnvironmentStringsA,int)(u32 p){ (void)p; return 1; }
EXPORT(FreeEnvironmentStringsW,int)(u32 p){ (void)p; return 1; }
EXPORT(RtlUnwind,void)(void*t,void*e,void*er,void*a){ (void)t;(void)e;(void)er;(void)a; putstr("[loader] RtlUnwind called\n"); }

/* GetProcAddress: search Driver.exe exports by name/ordinal */
static u32 pe_getproc(u32 mod, const char*name){
    if(!mod) return 0;
    u8*b=(u8*)mod;
    DOS*dos=(DOS*)b; if(dos->e_magic!=0x5A4D) return 0;
    u8*pe=b+dos->e_lfanew; if(*(u32*)pe!=0x00004550) return 0;
    OPT*o=(OPT*)(pe+24);
    u32 exp_rva=o->DataDir[0], exp_sz=o->DataDir[1];
    if(!exp_rva) return 0;
    u8*exp=b+exp_rva;
    u32 nnames=*(u32*)(exp+24), names=*(u32*)(exp+32), funcs=*(u32*)(exp+28), ords=*(u32*)(exp+36);
    for(u32 i=0;i<nnames;i++){
        u32 nr=((u32*)(b+names))[i];
        char*nm=(char*)(b+nr);
        if(strcmp_(nm,name)==0){
            u16 ord=((u16*)(b+ords))[i];
            return (u32)(b+((u32*)(b+funcs))[ord]);
        }
    }
    return 0;
}
static void *find_bind(const char*name);
EXPORT(GetProcAddress,u32)(u32 m,const char*n){
    if(m==(u32)g_base) return pe_getproc(m,n);
    void *impl = n ? find_bind(n) : 0;
    if(!impl){ putstr("[api] GetProcAddress "); putstr(n?n:"?"); putstr(" -> 0\n"); }
    return (u32)impl;
}
EXPORT(LoadLibraryA,u32)(const char*n){ putstr("[api] LoadLibraryA "); putstr(n?n:"?"); putstr("\n"); static u32 h=0x2000; return h++; }
EXPORT(LoadLibraryW,u32)(const u16*n){ (void)n; static u32 h=0x3000; return h++; }

/* ---------------- KERNEL32/USER32 real implementations ---------------- */
static long sys_gettimeofday(void *tv){ long r; __asm__ volatile("int $0x80":"=a"(r):"a"(78),"b"(tv),"c"(0):"memory"); return r; }
static long sys_nanosleep(long sec,long nsec){
    struct { long tv_sec, tv_nsec; } ts = {sec, nsec};
    long r; __asm__ volatile("int $0x80":"=a"(r):"a"(162),"b"(&ts),"c"(0):"memory"); return r;
}
typedef struct { u32 s, us; } TV;
static void now_tv(TV*t){ sys_gettimeofday(t); }
static u32 g_start_sec=0, g_start_usec=0;

/* fd-backed handles: 0x100..0x1ff */
static long g_fd[256]; static u8 g_fd_used[256];
static volatile u32 g_fd_lock=0;
static u32 fd_handle(long fd){
    spin_lock(&g_fd_lock);
    for(u32 i=0;i<256;i++) if(!g_fd_used[i]){ g_fd_used[i]=1; g_fd[i]=fd; spin_unlock(&g_fd_lock); return 0x100+i; }
    spin_unlock(&g_fd_lock);
    return 0;
}
static long handle_fd(u32 h){ if(h==1||h==2) return (long)h; u32 i = (h>=0x100&&h<0x200)?(h-0x100):0xffffffffu; return (i<256&&g_fd_used[i])?g_fd[i]:-1; }

static u32 u16_to_a(const u16*s,char*d,u32 max){
    u32 i=0; if(!s) return 0;
    for(; s[i] && i+1<max; i++) d[i]=(s[i]<128)?(char)s[i]:'?';
    if(max) d[i]=0; return i;
}
static void a_to_u16(const char*s,u16*d,u32 max){
    u32 i=0; if(!s) return;
    for(; s[i] && i+1<max; i++) d[i]=(u8)s[i];
    if(max) d[i]=0;
}

static long sys_llseek(long fd,u32 hi,u32 lo,u64*res,long wh){
    u64 tmp=0;
    long r;
    __asm__ volatile("int $0x80":"=a"(r):"a"(140),"b"(fd),"c"(hi),"d"(lo),"S"(&tmp),"D"(wh):"memory");
    if(r==0 && res) *res=tmp;
    return r;
}
static long sys_getdents64(long fd,void*buf,long cnt){
    long r; __asm__ volatile("int $0x80":"=a"(r):"a"(220),"b"(fd),"c"(buf),"d"(cnt):"memory"); return r;
}

static void win_to_unix(const char *in, char *out, u32 cap){
    if(!in||!cap){ if(cap)out[0]=0; return; }
    if(((in[0]>='A'&&in[0]<='Z')||(in[0]>='a'&&in[0]<='z')) && in[1]==':' && (in[2]=='\\'||in[2]=='/')) in+=3;
    while(in[0]=='.' && (in[1]=='\\'||in[1]=='/')) in+=2;
    u32 o=0;
    for(u32 i=0; in[i] && o+1<cap; i++){
        char c=in[i]=='\\' ? '/' : in[i];
        if(c=='/' && o>0 && out[o-1]=='/') continue;
        out[o++]=c;
    }
    if(o>1 && out[o-1]=='/') o--;
    out[o]=0;
}

static int find_ci_entry(const char *dir, const char *name, char *matched, u32 cap){
    long fd=sys_open(dir[0]?dir:".", 0x10000 /* O_RDONLY|O_DIRECTORY */, 0);
    if(fd<0) return 0;
    u8 buf[2048];
    for(;;){
        long n=sys_getdents64(fd,buf,sizeof buf);
        if(n<=0) break;
        long pos=0;
        while(pos<n){
            u16 reclen=*(u16*)(buf+pos+16);
            const char *dname=(const char*)(buf+pos+19);
            if(strcasecmp_(dname,name)==0){
                u32 k=0; while(dname[k] && k+1<cap){ matched[k]=dname[k]; k++; }
                matched[k]=0;
                sys_close(fd);
                return 1;
            }
            if(!reclen) break;
            pos+=reclen;
        }
    }
    sys_close(fd);
    return 0;
}

static void resolve_win_path(const char *in, char *out, u32 cap, int for_create){
    char norm[512];
    win_to_unix(in, norm, sizeof norm);
    if(!norm[0]){ out[0]='.'; out[1]=0; return; }
    long tfd=sys_open(norm,0,0);
    if(tfd>=0){ sys_close(tfd); u32 i=0; while(norm[i]&&i+1<cap){out[i]=norm[i];i++;} out[i]=0; return; }
    /* Walk components case-insensitively */
    u32 op=0;
    if(norm[0]=='/'){ out[op++]='/'; out[op]=0; }
    else { out[0]=0; }
    u32 p=(norm[0]=='/')?1:0;
    while(norm[p]){
        char comp[256]; u32 cl=0;
        while(norm[p] && norm[p]!='/' && cl+1<sizeof comp) comp[cl++]=norm[p++];
        comp[cl]=0;
        int is_last = (norm[p]==0);
        if(norm[p]=='/') p++;
        char matched[256];
        const char *use = comp;
        if(find_ci_entry(out[0]?out:".", comp, matched, sizeof matched)){
            use = matched;
        } else if(!is_last || !for_create){
            if(op>0 && out[op-1]!='/' && op+1<cap) out[op++]='/';
            for(u32 k=0; comp[k] && op+1<cap; k++) out[op++]=comp[k];
            if(!is_last && op+1<cap) out[op++]='/';
            for(; norm[p] && op+1<cap; p++) out[op++]=norm[p];
            break;
        }
        if(op>0 && out[op-1]!='/' && op+1<cap) out[op++]='/';
        for(u32 k=0; use[k] && op+1<cap; k++) out[op++]=use[k];
        out[op]=0;
    }
    out[op]=0;
}

static void ensure_parent_dirs(const char *path){
    char tmp[512]; u32 i=0;
    for(; path[i] && i+1<sizeof tmp; i++){
        if(path[i]=='/' && i>0){ tmp[i]=0; sys_mkdir(tmp,0755); }
        tmp[i]=path[i];
    }
}

#include "checkpoints.inc"
/* DGL2 adds an inherited checkpoint channel. The staging file supplies
 * Win32 seek/read semantics while the browser owns the durable copy. */
static int checkpoint_fd=-1;
static volatile u32 checkpoint_lock;
static int sync_browser_save(void){
    u8 one=1,ack=0;
    long n;
    do n=sys_write(checkpoint_fd,&one,1);while(n==-4);
    if(n!=1)return 0;
    do n=sys_read(checkpoint_fd,&ack,1);while(n==-4);
    return n==1&&ack==1;
}
EXPORT(CreateFileA,u32)(const char*path,u32 acc,u32 sh,void*sa,u32 disp,u32 fl,void*tm){
    (void)sh;(void)sa;(void)fl;(void)tm;
    long of=0;
    if((acc&0x80000000u)&&(acc&0x40000000u)) of=2; else if(acc&0x40000000u) of=1; else of=0;
    int create = (disp==2||disp==4);
    if(create) of|=0x40;
    if(disp==2||disp==5) of|=0x200;
    char upath[512];
    resolve_win_path(path, upath, sizeof upath, create);
    if(create) ensure_parent_dirs(upath);
    PendingSave save={0};
    int staged=disp==2&&(acc&0x40000000u)&&profile_path(upath);
    long fd=staged?open_save(&save,upath,of):sys_open(upath,of,0644);
    if(fd<0){
        static u32 miss_budget=40;
        if(miss_budget){ miss_budget--; putstr("[fs] CreateFile miss: "); putstr(path?path:"?"); putstr(" -> "); putstr(upath); putstr("\n"); }
        SetLastError(2); return 0xFFFFFFFFu;
    }
    u32 h=fd_handle(fd);
    if(!h){
        sys_close(fd);
        if(staged)sc3(10,(long)save.temp,0,0);
        SetLastError(4);return 0xFFFFFFFFu;
    }
    if(staged)memcpy_(&pending_saves[h-0x100],&save,sizeof save);
    return h;
}
EXPORT(CreateFileW,u32)(const u16*path,u32 acc,u32 sh,void*sa,u32 disp,u32 fl,void*tm){
    char a[512]; u16_to_a(path,a,sizeof a); return CreateFileA(a,acc,sh,sa,disp,fl,tm);
}
EXPORT(SetEvent,int)(u32 h);
EXPORT(ReadFile,int)(u32 h,void*b,u32 n,u32*rd,void*ov){
    long fd=handle_fd(h);
    if(fd<0){ SetLastError(6); if(rd)*rd=0; return 0; }
    long r=0;
    if(ov){
        u32 *ovp=(u32*)ov;
        u32 lo=ovp[2], hi=ovp[3], hev=ovp[4];
        spin_lock(&g_fd_lock);
        u64 cur=0;
        sys_llseek(fd,0,0,&cur,1);
        sys_llseek(fd,hi,lo,0,0);
        r=sys_read(fd,b,n);
        sys_llseek(fd,(u32)(cur>>32),(u32)cur,0,0);
        spin_unlock(&g_fd_lock);
        if(r<0){ SetLastError(29); if(rd)*rd=0; return 0; }
        ovp[0]=0; ovp[1]=(u32)r;
        if(hev) SetEvent(hev);
    } else {
        r=sys_read(fd,b,n);
        if(r<0){ SetLastError(29); if(rd)*rd=0; return 0; }
    }
    if(rd)*rd=(u32)r;
    SetLastError(0);
    return 1;
}
EXPORT(WriteFile,int)(u32 h,const void*b,u32 n,u32*wr,void*ov){
    long fd=handle_fd(h);
    if(fd<0){ SetLastError(6); if(wr)*wr=0; return 0; }
    PendingSave *save=h>=0x100&&h<0x200?&pending_saves[h-0x100]:0;
    if(save&&!save->path[0])save=0;
    u64 offset=0;
    if(save){
        if(ov)offset=((u64)((u32*)ov)[3]<<32)|((u32*)ov)[2];
        else if(sys_llseek(fd,0,0,&offset,1)<0)save->failed=1;
    }
    long r=0;
    if(ov){
        u32 *ovp=(u32*)ov;
        u32 lo=ovp[2], hi=ovp[3];
        spin_lock(&g_fd_lock);
        u64 cur=0;
        r=sys_llseek(fd,0,0,&cur,1);
        if(!r)r=sys_llseek(fd,hi,lo,0,0);
        if(!r){
            r=sys_write(fd,b,n);
            if(sys_llseek(fd,(u32)(cur>>32),(u32)cur,0,0)<0)r=-1;
        }
        spin_unlock(&g_fd_lock);
    } else {
        r=sys_write(fd,b,n);
    }
    if(save){
        if(r>=0&&(u32)r!=n)r=-28;
        /* The game fills the profile sequentially. A seek past the last
         * written byte must not turn a missing block into a valid save. */
        if(r<0||offset>save->written||n>PROFILE_BYTES-offset)save->failed=1;
        else if(offset+n>save->written)save->written=(u32)offset+n;
    }
    if(r<0){SetLastError(r==-28?112:29);if(wr)*wr=0;return 0;}
    if(wr)*wr=(u32)r;
    if(ov){
        u32 *ovp=(u32*)ov;
        ovp[0]=0;ovp[1]=(u32)r;
        if(ovp[4])SetEvent(ovp[4]);
    }
    SetLastError(0);
    return 1;
}
EXPORT(GetOverlappedResult,int)(u32 h,void*ov,u32*bytes,int wait){
    (void)h;(void)wait;
    if(bytes) *bytes = ov ? ((u32*)ov)[1] : 0;
    SetLastError(0);
    return 1;
}
EXPORT(SetFilePointer,u32)(u32 h,long dist,long*high,u32 method){
    long fd=handle_fd(h); if(fd<0){ SetLastError(6); return 0xFFFFFFFFu; }
    u32 hi = high ? (u32)(*high) : ((dist<0 && method!=0) ? 0xFFFFFFFFu : 0u);
    u64 res=0;
    long r=sys_llseek(fd,hi,(u32)dist,&res,(long)method);
    if(r<0){ SetLastError(29); return 0xFFFFFFFFu; }
    if(high) *high=(long)(res>>32);
    SetLastError(0);
    return (u32)res;
}
EXPORT(GetFileSizeEx,int)(u32 h,u64*out){
    long fd=handle_fd(h); if(fd<0||!out) return 0;
    u64 cur=0, end=0;
    spin_lock(&g_fd_lock);
    sys_llseek(fd,0,0,&cur,1);
    sys_llseek(fd,0,0,&end,2);
    sys_llseek(fd,(u32)(cur>>32),(u32)cur,0,0);
    spin_unlock(&g_fd_lock);
    *out=end; return 1;
}
static void kobj_close(u32 h);
EXPORT(CloseHandle,int)(u32 h){
    if(h>=0x100 && h<0x200){
        spin_lock(&g_fd_lock);
        long fd=handle_fd(h);
        if(fd<0){spin_unlock(&g_fd_lock);SetLastError(6);return 0;}
        PendingSave *save=&pending_saves[h-0x100],closing;
        int staged=save->path[0]!=0;
        if(staged)memcpy_(&closing,save,sizeof closing);
        save->path[0]=0;
        g_fd_used[h-0x100]=0;
        spin_unlock(&g_fd_lock);
        /* A slow directory sync must not stall asset streaming. */
        int browser=staged&&checkpoint_fd>=0;
        if(browser)spin_lock(&checkpoint_lock);
        int ok=staged?finish_save(&closing,fd):sys_close(fd)==0;
        if(browser){
            if(ok)ok=sync_browser_save();
            spin_unlock(&checkpoint_lock);
            putstr(ok?"[profile] Browser committed autosave\n":"[profile] Browser save failed\n");
        }
        if(!ok)SetLastError(29);
        return ok;
    }
    kobj_close(h);
    return 1;
}
#include "find_files.inc"
EXPORT(GetFileType,u32)(u32 h){ if(h==1||h==2) return 3; return handle_fd(h)>=0?1:0; }
EXPORT(GetFileAttributesA,u32)(const char*p){
    char upath[512]; resolve_win_path(p, upath, sizeof upath, 0);
    long dfd=sys_open(upath,0x10000 /* O_DIRECTORY */,0);
    if(dfd>=0){ sys_close(dfd); return 0x10; /* FILE_ATTRIBUTE_DIRECTORY */ }
    long fd=sys_open(upath,0,0);
    if(fd<0){ SetLastError(2); return 0xFFFFFFFFu; }
    sys_close(fd); return 0x80; /* FILE_ATTRIBUTE_NORMAL */
}
EXPORT(GetFileAttributesExA,int)(const char*p,u32 lvl,u32*info){
    (void)lvl;
    if(!info) return 0;
    memset_(info,0,36);
    char upath[512]; resolve_win_path(p, upath, sizeof upath, 0);
    long dfd=sys_open(upath,0x10000,0);
    if(dfd>=0){ sys_close(dfd); info[0]=0x10; return 1; }
    long fd=sys_open(upath,0,0);
    if(fd<0){ SetLastError(2); return 0; }
    u64 sz=0;
    sys_llseek(fd,0,0,&sz,2);
    sys_close(fd);
    info[0]=0x80;
    info[7]=(u32)(sz>>32); /* nFileSizeHigh */
    info[8]=(u32)sz;       /* nFileSizeLow */
    return 1;
}
EXPORT(GetFileAttributesW,u32)(const u16*p){ char a[512]; u16_to_a(p,a,sizeof a); return GetFileAttributesA(a); }
EXPORT(DeleteFileA,int)(const char*p){ (void)p; return 0; }
EXPORT(MoveFileA,int)(const char*a,const char*b){ (void)a;(void)b; return 0; }
EXPORT(CreateDirectoryA,int)(const char*p,void*sa){
    (void)sa;
    if(!p){ SetLastError(3); return 0; }
    char upath[512]; resolve_win_path(p, upath, sizeof upath, 1);
    ensure_parent_dirs(upath);
    long r=sys_mkdir(upath,0755);
    if(r==0){ SetLastError(0); return 1; }
    if(r==-17){ SetLastError(183); return 0; } /* ERROR_ALREADY_EXISTS */
    SetLastError(3); return 0;
}
EXPORT(GetFullPathNameA,u32)(const char*p,u32 n,char*o,char**fp){ (void)fp; u32 i=0; if(o&&n){ for(;p[i]&&i+1<n;i++)o[i]=p[i]; o[i]=0; } return i; }
EXPORT(GetDriveTypeA,u32)(const char*p){ (void)p; return 3; }
EXPORT(GetLogicalDriveStringsA,u32)(u32 n,char*b){ if(n>=6&&b){ const char*s="C:\\\0"; for(int i=0;i<5;i++)b[i]=s[i]; return 4; } return 0; }
static int file_result(u32 h,long r){
    if(r>=0)return 1;
    if(h>=0x100&&h<0x200)pending_saves[h-0x100].failed=1;
    SetLastError(r==-9?6:r==-28?112:29);
    return 0;
}
EXPORT(FlushFileBuffers,int)(u32 h){
    long fd=handle_fd(h);
    return file_result(h,fd<0?-9:sync_file(fd));
}
EXPORT(SetEndOfFile,int)(u32 h){
    long fd=handle_fd(h);
    if(fd<0)return file_result(h,-9);
    u64 pos;
    spin_lock(&g_fd_lock);
    long r=sys_llseek(fd,0,0,&pos,1);
    if(!r)r=sc3(194,fd,(u32)pos,(u32)(pos>>32));
    if(!r&&h>=0x100&&h<0x200&&pos<pending_saves[h-0x100].written)
        pending_saves[h-0x100].written=(u32)pos;
    spin_unlock(&g_fd_lock);
    return file_result(h,r);
}
EXPORT(GetFileTime,int)(u32 h,void*a,void*b,void*c){ (void)h;(void)a;(void)b;(void)c; return 1; }

/* locale / string conversion */
EXPORT(MultiByteToWideChar,int)(u32 cp,u32 fl,const char*s,int sl,u16*d,int dl){
    (void)cp;(void)fl;
    if(!s) return 0;
    if(sl<0) sl=(int)strlen_(s)+1;
    if(!d||dl<=0) return sl;
    int n=sl<dl?sl:dl;
    for(int i=0;i<n;i++) d[i]=(u8)s[i];
    return n;
}
EXPORT(WideCharToMultiByte,int)(u32 cp,u32 fl,const u16*s,int sl,char*d,int dl,const char*def,void*used){
    (void)cp;(void)fl;(void)def;(void)used;
    if(!s) return 0;
    int len=0; while(s[len]) len++;
    if(sl>=0&&sl<len) len=sl;
    if(!d||dl<=0) return len+1;
    int n=len<dl-1?len:dl-1;
    for(int i=0;i<n;i++) d[i]=(s[i]<128)?(char)s[i]:'?';
    d[n]=0; return n;
}
EXPORT(GetACP,u32)(void){ return 1252; }
EXPORT(GetOEMCP,u32)(void){ return 437; }
EXPORT(GetConsoleCP,u32)(void){ return 437; }
EXPORT(GetConsoleOutputCP,u32)(void){ return 437; }
EXPORT(IsValidCodePage,int)(u32 cp){ return cp==1252||cp==437||cp==65001||cp==0||cp==1?1:0; }
EXPORT(IsValidLocale,int)(u32 l,u32 f){ (void)l;(void)f; return 1; }
EXPORT(GetUserDefaultLCID,u32)(void){ return 0x409; }
EXPORT(GetLocaleInfoA,int)(u32 l,u32 t,char*b,int n){ (void)l;(void)t;(void)b;(void)n; return 0; }
EXPORT(GetLocaleInfoW,int)(u32 l,u32 t,u16*b,int n){ (void)l;(void)t;(void)b;(void)n; return 0; }
EXPORT(LCMapStringW,int)(u32 l,u32 f,const u16*s,int sl,u16*d,int dl){ (void)l;(void)f;(void)s;(void)sl;(void)d;(void)dl; return 0; }
EXPORT(LCMapStringA,int)(u32 l,u32 f,const char*s,int sl,char*d,int dl){ (void)l;(void)f;(void)s;(void)sl;(void)d;(void)dl; return 0; }
EXPORT(GetStringTypeW,int)(u32 t,const u16*s,int n,u16*o){ (void)t;(void)s;(void)n;(void)o; return 0; }
EXPORT(GetStringTypeA,int)(u32 t,u32 cp,const char*s,int n,u16*o){ (void)t;(void)cp;(void)s;(void)n;(void)o; return 0; }
EXPORT(CompareStringA,int)(u32 l,u32 f,const char*a,int na,const char*b,int nb){
    (void)l;(void)f; if(na<0)na=(int)strlen_(a); if(nb<0)nb=(int)strlen_(b);
    int n=na<nb?na:nb;
    for(int i=0;i<n;i++) if((u8)a[i]!=(u8)b[i]) return (u8)a[i]<(u8)b[i]?1:3;
    return na==nb?2:(na<nb?1:3);
}
EXPORT(CompareStringW,int)(u32 l,u32 f,const u16*a,int na,const u16*b,int nb){
    (void)l;(void)f; int n=na<nb?na:nb; for(int i=0;i<n;i++) if(a[i]!=b[i]) return a[i]<b[i]?1:3;
    return na==nb?2:(na<nb?1:3);
}
EXPORT(GetCPInfo,int)(u32 cp,void*ci){ (void)cp; if(ci) memset_(ci,0,20); return 1; }
EXPORT(GetTimeZoneInformation,u32)(void*o){ if(o) memset_(o,0,172); return 0; }
EXPORT(EnumSystemLocalesA,int)(void*cb,u32 f){ (void)cb;(void)f; return 1; }
EXPORT(GetSystemInfo,void)(void*si){
    if(!si) return; u32*p=si;
    /* SYSTEM_INFO is exactly 0x24 bytes: never write past p[8] again.
     * The game refuses to boot on a single core, so report 4 like a normal PC. */
    p[0]=0; p[1]=4096; p[2]=0x10000; p[3]=0x7ffeffff; p[4]=0x0000000f; p[5]=4; p[6]=586;
    p[7]=65536; p[8]=0x00060a00;
}
EXPORT(GetVersionExA,int)(void*vi){
    u32*p=vi; if(!p) return 0;
    if(p[0]>=148){ p[1]=5; p[2]=1; p[3]=2600; p[4]=2; char*s=(char*)&p[5]; const char*c="Service Pack 3"; for(u32 i=0;i<13;i++) s[i]=c[i]; }
    return 1;
}
EXPORT(GetComputerNameA,int)(char*b,u32*n){ const char*c="linux"; u32 i=0; if(b)for(;c[i];i++)b[i]=c[i]; if(n)*n=i; return 1; }
EXPORT(GetTickCount,u32)(void){ TV t; now_tv(&t); if(!g_start_sec){g_start_sec=t.s;g_start_usec=t.us;} return (t.s-g_start_sec)*1000+t.us/1000-g_start_usec/1000; }
EXPORT(QueryPerformanceCounter,int)(u64*c){ TV t; now_tv(&t); if(c){ *c=(u64)t.s*1000000ULL+(u64)t.us; } return 1; }
EXPORT(QueryPerformanceFrequency,int)(u64*f){ if(f){ *f=1000000ULL; } return 1; }
static int leap(u32 year){return year%4==0&&(year%100!=0||year%400==0);}
EXPORT(GetSystemTime,void)(void*st){
    TV t;now_tv(&t);
    u16 *p=st;if(!p)return;
    u32 days=t.s/86400,rem=t.s%86400,y=1970,m=0;
    p[2]=(days+4)%7;
    while(days>=365+leap(y)){days-=365+leap(y);y++;}
    u32 months[]={31,28+leap(y),31,30,31,30,31,31,30,31,30,31};
    while(days>=months[m])days-=months[m++];
    p[0]=y;p[1]=m+1;p[3]=days+1;p[4]=rem/3600;
    p[5]=rem/60%60;p[6]=rem%60;p[7]=t.us/1000;
}
EXPORT(GetLocalTime,void)(void*st){ GetSystemTime(st); }
EXPORT(Sleep,void)(u32 ms){ if(ms==0){ sys_sched_yield(); return; } sys_nanosleep(ms/1000,(ms%1000)*1000000); }
EXPORT(SleepEx,u32)(u32 ms,int alert){ (void)alert; Sleep(ms); return 0; }
EXPORT(SwitchToThread,int)(void){ sys_sched_yield(); return 1; }
EXPORT(IsDebuggerPresent,int)(void){ return 0; }
EXPORT(OutputDebugStringA,void)(const char*s){ putstr("[dbg] "); putstr(s); putstr("\n"); }
EXPORT(SetEnvironmentVariableA,int)(const char*n,const char*v){ (void)n;(void)v; return 1; }
EXPORT(ExpandEnvironmentStringsA,u32)(const char*s,char*d,u32 n){ u32 i=0; if(d)for(;s[i]&&i+1<n;i++)d[i]=s[i]; if(d&&n)d[i]=0; return i+1; }
EXPORT(ExpandEnvironmentStringsW,u32)(const u16*s,u16*d,u32 n){ u32 i=0; if(d)for(;s[i]&&i+1<n;i++)d[i]=s[i]; if(d&&n)d[i]=0; return i+1; }
EXPORT(GetStdHandle,u32)(u32 t){ return t==0xfffffff6u?0: t==0xfffffff5u?1:2; }
EXPORT(SetStdHandle,int)(u32 t,u32 h){ (void)t;(void)h; return 1; }
EXPORT(GetConsoleMode,int)(u32 h,long*m){ (void)h; if(m)*m=0; return 0; }
EXPORT(SetConsoleMode,int)(u32 h,u32 m){ (void)h;(void)m; return 1; }
EXPORT(WriteConsoleA,int)(u32 h,const void*b,u32 n,u32*w,void*r){ return WriteFile(h,b,n,w,r); }
EXPORT(WriteConsoleW,int)(u32 h,const u16*b,u32 n,u32*w,void*r){ (void)h;(void)b;(void)n; if(w)*w=n; (void)r; return 1; }
EXPORT(SetHandleCount,u32)(u32 n){ return n; }
EXPORT(FlushConsoleInputBuffer,int)(u32 h){ (void)h; return 1; }
EXPORT(ReadConsoleInputA,int)(u32 h,void*b,u32 n,u32*r){ (void)h;(void)b;(void)n; if(r)*r=0; return 1; }
EXPORT(GetConsoleInputCP,u32)(void){ return 437; }
EXPORT(MessageBoxA,int)(void*hwnd,const char*text,const char*caption,u32 type){
    (void)hwnd;(void)type;
    putstr("\n[messagebox] caption: "); putstr(caption?caption:"(null)");
    putstr("\n[messagebox] text: "); putstr(text?text:"(null)"); putstr("\n\n");
    return 1;
}
EXPORT(MessageBoxW,int)(void*hwnd,const u16*text,const u16*caption,u32 type){
    char t[1024]={0}, c[256]={0}; u16_to_a(text,t,sizeof t); u16_to_a(caption,c,sizeof c);
    return MessageBoxA(hwnd,t,c,type);
}
/* SHELL32: hand out a usable path instead of leaving buffers empty */
static void set_path_a(char*out){ if(out){ out[0]='.'; out[1]=0; } }
EXPORT(PathAddBackslashA,char*)(char*p){
    if(!p) return 0;
    u32 n=strlen_(p);
    if(n>0 && (p[n-1]=='\\'||p[n-1]=='/')) return p;
    p[n]='\\'; p[n+1]=0; return p;
}
EXPORT(PathRemoveBackslashA,char*)(char*p){
    if(!p) return 0;
    u32 n=strlen_(p);
    if(n>1 && p[n-1]=='\\') p[n-1]=0;
    return p;
}
EXPORT(PathRemoveArgsA,void)(char*p){
    if(!p) return;
    int in_q=0;
    for(u32 i=0;p[i];i++){
        if(p[i]=='"') in_q=!in_q;
        else if(!in_q && (p[i]==' '||p[i]=='\t')){ p[i]=0; break; }
    }
}
EXPORT(PathUnquoteSpacesA,int)(char*p){
    if(!p) return 0;
    u32 n=strlen_(p);
    if(n>=2 && p[0]=='"' && p[n-1]=='"'){
        for(u32 i=0;i<n-2;i++) p[i]=p[i+1];
        p[n-2]=0;
        return 1;
    }
    return 0;
}
EXPORT(PathUnquoteSpacesW,int)(u16*p){
    if(!p) return 0;
    u32 n=0; while(p[n]) n++;
    if(n>=2 && p[0]=='"' && p[n-1]=='"'){
        for(u32 i=0;i<n-2;i++) p[i]=p[i+1];
        p[n-2]=0;
        return 1;
    }
    return 0;
}
EXPORT(PathRemoveFileSpecA,int)(char*p){
    if(!p) return 0;
    int last=-1;
    for(int i=0;p[i];i++) if(p[i]=='\\'||p[i]=='/') last=i;
    if(last>=0){ p[last]=0; return 1; }
    if(p[0]){ p[0]=0; return 1; }
    return 0;
}
EXPORT(PathStripPathA,void)(char*p){
    if(!p) return;
    int last=-1;
    for(int i=0;p[i];i++) if(p[i]=='\\'||p[i]=='/') last=i;
    if(last>=0){
        const char*s=p+last+1; u32 i=0;
        while(s[i]){ p[i]=s[i]; i++; }
        p[i]=0;
    }
}
EXPORT(SHGetSpecialFolderPathA,int)(void*hwnd,char*p,int csidl,int create){ (void)hwnd;(void)csidl;(void)create; set_path_a(p); return 1; }
EXPORT(SHGetFolderPathA,int)(void*hwnd,int csidl,void*tok,u32 flags,char*p){ (void)hwnd;(void)csidl;(void)tok;(void)flags; set_path_a(p); return 0; }
EXPORT(SHGetPathFromIDListA,int)(const void*pidl,char*p){ (void)pidl; set_path_a(p); return 1; }
/* ---------------- Unified kernel objects & real threads ---------------- */
#define KOBJ_NONE   0
#define KOBJ_EVENT  1
#define KOBJ_SEM    2
#define KOBJ_THREAD 3
#define MAX_KOBJS   256
#define KOBJ_BASE   0x1000u
#define THREAD_STACK_SIZE 0x100000  /* 1 MB stack */
#define THREAD_TEB_SIZE   0x1000    /* 4 KB TEB */

typedef struct {
    volatile u32 kind;          /* 0=free, 1=event, 2=sem, 3=thread */
    volatile u32 closed;        /* 1 if CloseHandle called */
    /* Event / Thread done futex */
    volatile u32 state;         /* Event: 0/1; Thread: 1=running, 2=finished */
    u32          manual_reset;
    /* Semaphore */
    volatile s32 sem_count;
    s32          sem_max;
    /* Thread */
    volatile u32 done_futex;    /* 0=running, 1=finished */
    volatile u32 suspended;     /* 1=suspended, 0=running */
    u32          exit_code;
    u32          start_addr;
    void        *start_arg;
    u32          tid;
    u8          *stack_mem;
    u32          stack_sz;
    u8          *teb_mem;
} KOBJ;

static KOBJ g_kobjs[MAX_KOBJS];
static volatile u32 g_kobj_lock = 0;

static u32 kobj_alloc(u32 kind, KOBJ **out){
    spin_lock(&g_kobj_lock);
    for(u32 i=0;i<MAX_KOBJS;i++){
        if(g_kobjs[i].kind==KOBJ_NONE || (g_kobjs[i].kind==KOBJ_THREAD && g_kobjs[i].state==2 && g_kobjs[i].closed)){
            memset_(&g_kobjs[i],0,sizeof(KOBJ));
            g_kobjs[i].kind=kind;
            spin_unlock(&g_kobj_lock);
            if(out)*out=&g_kobjs[i];
            return KOBJ_BASE+i;
        }
    }
    spin_unlock(&g_kobj_lock);
    return 0;
}

static KOBJ *kobj_get(u32 h){
    if(h<KOBJ_BASE || h>=KOBJ_BASE+MAX_KOBJS) return 0;
    KOBJ *o=&g_kobjs[h-KOBJ_BASE];
    return o->kind!=KOBJ_NONE ? o : 0;
}

static void kobj_close(u32 h){
    KOBJ *o=kobj_get(h);
    if(!o) return;
    if(o->kind==KOBJ_THREAD){
        o->closed=1;
    } else {
        spin_lock(&g_kobj_lock);
        o->kind=KOBJ_NONE;
        spin_unlock(&g_kobj_lock);
    }
}

EXPORT(CreateSemaphoreA,u32)(void*sa,long initial,long max,const char*name){
    (void)sa;(void)name;
    KOBJ *o=0; u32 h=kobj_alloc(KOBJ_SEM,&o);
    if(!h) return 0;
    o->sem_count=(s32)initial; o->sem_max=(s32)(max>0?max:1);
    return h;
}
EXPORT(CreateSemaphoreW,u32)(void*sa,long i,long m,const u16*n){ (void)n; return CreateSemaphoreA(sa,i,m,0); }
EXPORT(ReleaseSemaphore,int)(u32 h,long n,long*prev){
    KOBJ *o=kobj_get(h);
    if(!o||o->kind!=KOBJ_SEM||n<=0) return 0;
    s32 old=__sync_fetch_and_add(&o->sem_count,(s32)n);
    if(prev)*prev=old;
    sys_futex(&o->sem_count,FUTEX_WAKE,(int)n,0,0,0);
    return 1;
}
EXPORT(CreateEventA,u32)(void*sa,int manual,int init,const char*name){
    (void)sa;(void)name;
    KOBJ *o=0; u32 h=kobj_alloc(KOBJ_EVENT,&o);
    if(!h) return 0;
    o->manual_reset=manual?1:0;
    o->state=init?1:0;
    return h;
}
EXPORT(CreateEventW,u32)(void*sa,int manual,int init,const u16*name){ (void)name; return CreateEventA(sa,manual,init,0); }
EXPORT(SetEvent,int)(u32 h){
    KOBJ *o=kobj_get(h);
    if(!o||o->kind!=KOBJ_EVENT) return 0;
    __sync_lock_test_and_set(&o->state,1);
    sys_futex(&o->state,FUTEX_WAKE,0x7fffffff,0,0,0);
    return 1;
}
EXPORT(ResetEvent,int)(u32 h){
    KOBJ *o=kobj_get(h);
    if(!o||o->kind!=KOBJ_EVENT) return 0;
    __sync_lock_test_and_set(&o->state,0);
    return 1;
}
EXPORT(WSACreateEvent,u32)(void){ return CreateEventA(0,1,0,0); }
EXPORT(WSAResetEvent,int)(u32 h){ return ResetEvent(h); }
EXPORT(WSACloseEvent,int)(u32 h){ return CloseHandle(h); }

/* Standalone asm clone: child immediately calls thread_trampoline(slot) on child stack */
extern long raw_clone_child(unsigned long flags, void *child_stack);
__asm__(
".text\n"
".globl raw_clone_child\n"
".type raw_clone_child, @function\n"
"raw_clone_child:\n"
" push %ebx\n"
" push %esi\n"
" push %edi\n"
" mov 16(%esp), %ebx\n"
" mov 20(%esp), %ecx\n"
" xor %edx, %edx\n"
" xor %esi, %esi\n"
" xor %edi, %edi\n"
" mov $120, %eax\n"
" int $0x80\n"
" test %eax, %eax\n"
" jnz 1f\n"
" xor %ebp, %ebp\n"
" pop %eax\n"
" call *%eax\n"
" mov $1, %eax\n"
" xor %ebx, %ebx\n"
" int $0x80\n"
"1:\n"
" pop %edi\n"
" pop %esi\n"
" pop %ebx\n"
" ret\n"
".size raw_clone_child, .-raw_clone_child\n"
);

EXPORT(ExitThread,void)(u32 code){
    u8 *teb=cur_teb();
    u32 slot=teb ? *(u32*)(teb+0xF80) : 0xFFFFFFFFu;
    if(slot < MAX_KOBJS){
        KOBJ *o=&g_kobjs[slot];
        if(o->kind==KOBJ_THREAD){
            o->exit_code=code;
            __sync_lock_test_and_set(&o->state,2);
            __sync_lock_test_and_set(&o->done_futex,1);
            sys_futex(&o->done_futex,FUTEX_WAKE,0x7fffffff,0,0,0);
        }
    }
    sys_exit_thread((long)code);
}

static void __attribute__((used)) thread_trampoline(u32 slot){
    KOBJ *o=&g_kobjs[slot];
    u8 *teb=o->teb_mem;
    if(teb){
        *(u32*)(teb+0x24)=(u32)sys_gettid();
        struct { u32 entry, base, limit, flags; } desc;
        desc.entry=(u32)-1; desc.base=(u32)teb;
        desc.limit=0xFFFFF; desc.flags=0x51;
        long r; __asm__ volatile("int $0x80":"=a"(r):"a"(243),"b"(&desc):"memory");
        if(r==0){
            u32 sel=((desc.entry&0xffff)<<3)|3;
            __asm__ volatile("mov %0, %%fs"::"r"((u16)sel));
        }
    }
    while(o->suspended){
        sys_futex(&o->suspended,FUTEX_WAIT,1,0,0,0);
    }
    u32 rc=0;
    if(o->start_addr){
        u32 (__attribute__((stdcall)) *fn)(void*)=(void*)o->start_addr;
        rc=fn(o->start_arg);
    }
    ExitThread(rc);
}

EXPORT(CreateThread,u32)(void*sa,u32 stack_size,void*start,void*arg,u32 flags,u32*tid){
    (void)sa;
    if(!start) return 0;
    u32 ssz=stack_size>=THREAD_STACK_SIZE ? ((stack_size+0xfff)&~0xfffu) : THREAD_STACK_SIZE;
    u8 *stack_mem=(u8*)sys_mmap(0,ssz,PROT_R|PROT_W,MAP_PRIV|MAP_ANON,-1,0);
    if((u32)stack_mem>=0xfffff000u) return 0;
    u8 *teb_mem=(u8*)sys_mmap(0,THREAD_TEB_SIZE,PROT_R|PROT_W,MAP_PRIV|MAP_ANON,-1,0);
    if((u32)teb_mem>=0xfffff000u) return 0;
    memset_(teb_mem,0,THREAD_TEB_SIZE);

    u32 *tlsarr=(u32*)xalloc(64*4);
    if(!tlsarr) return 0;
    memset_(tlsarr,0,64*4);
    if(g_pe_tls_sz || g_pe_tls_zf){
        u32 total=g_pe_tls_sz+g_pe_tls_zf;
        u8 *blk=(u8*)xalloc(total);
        if(blk){
            memset_(blk,0,total);
            if(g_pe_tls_sz && g_pe_tls_start) memcpy_(blk,(void*)g_pe_tls_start,g_pe_tls_sz);
            tlsarr[g_pe_tls_idx]=(u32)blk;
        }
    }

    KOBJ *o=0;
    u32 handle=kobj_alloc(KOBJ_THREAD,&o);
    if(!handle) return 0;
    u32 slot=handle-KOBJ_BASE;

    *(u32*)(teb_mem+0x00)=0xFFFFFFFFu;
    *(u32*)(teb_mem+0x04)=(u32)(stack_mem+ssz);
    *(u32*)(teb_mem+0x08)=(u32)stack_mem;
    *(u32*)(teb_mem+0x18)=(u32)teb_mem;
    *(u32*)(teb_mem+0x20)=1234;
    *(u32*)(teb_mem+0x24)=slot+2;
    *(u32*)(teb_mem+0x2C)=(u32)tlsarr;
    *(u32*)(teb_mem+0x30)=(u32)g_peb;
    *(u32*)(teb_mem+0xF80)=slot;

    o->state=1;
    o->done_futex=0;
    o->suspended=(flags&4u)?1:0;
    o->exit_code=0;
    o->start_addr=(u32)start;
    o->start_arg=arg;
    o->stack_mem=stack_mem;
    o->stack_sz=ssz;
    o->teb_mem=teb_mem;

    void **sp=(void**)(stack_mem+ssz);
    sp[-2]=(void*)thread_trampoline;
    sp[-1]=(void*)slot;
    sp-=2;

    long r=raw_clone_child(CLONE_VM|CLONE_FS|CLONE_FILES|CLONE_SIGHAND|CLONE_THREAD, sp);
    if(r<0){
        spin_lock(&g_kobj_lock);
        o->kind=KOBJ_NONE;
        spin_unlock(&g_kobj_lock);
        return 0;
    }
    o->tid=(u32)r;
    if(tid) *tid=(u32)r;
    putstr("[thread] CreateThread slot="); putdec(slot);
    putstr(" tid="); putdec((u32)r);
    putstr(" start="); puthex((u32)start);
    putstr(" arg="); puthex((u32)arg);
    putstr(" flags="); puthex(flags);
    putstr(" stack="); puthex((u32)stack_mem); putstr(".."); puthex((u32)(stack_mem+ssz));
    putstr(" ra="); puthex((u32)__builtin_return_address(0));
    putstr("\n");
    return handle;
}

static u32 now_ms(void){
    TV t; now_tv(&t);
    if(!g_start_sec){ g_start_sec=t.s; g_start_usec=t.us; }
    return (t.s-g_start_sec)*1000u + t.us/1000u-g_start_usec/1000u;
}

static int try_acquire_kobj(KOBJ *o){
    if(o->kind==KOBJ_THREAD){
        return o->state==2 ? 1 : 0;
    }
    if(o->kind==KOBJ_EVENT){
        if(o->manual_reset) return o->state!=0;
        return __sync_bool_compare_and_swap(&o->state,1,0);
    }
    if(o->kind==KOBJ_SEM){
        for(;;){
            s32 c=o->sem_count;
            if(c<=0) return 0;
            if(__sync_bool_compare_and_swap(&o->sem_count,c,c-1)) return 1;
        }
    }
    return 1;
}

EXPORT(WaitForSingleObject,u32)(u32 h,u32 ms){
    KOBJ *o=kobj_get(h);
    if(!o) return 0;
    if(try_acquire_kobj(o)) return 0;
    if(ms==0) return 0x102u; /* WAIT_TIMEOUT */
    u32 start = now_ms();
    for(;;){
        if(try_acquire_kobj(o)) return 0;
        struct { long tv_sec, tv_nsec; } ts, *pts=0;
        if(ms!=0xFFFFFFFFu){
            u32 elapsed=now_ms()-start;
            if(elapsed>=ms) return 0x102u;
            u32 rem=ms-elapsed;
            ts.tv_sec=(long)(rem/1000u);
            ts.tv_nsec=(long)((rem%1000u)*1000000u);
            pts=&ts;
        }
        if(o->kind==KOBJ_THREAD){
            if(o->done_futex==0) sys_futex(&o->done_futex,FUTEX_WAIT,0,pts,0,0);
        } else if(o->kind==KOBJ_EVENT){
            if(o->state==0) sys_futex(&o->state,FUTEX_WAIT,0,pts,0,0);
        } else if(o->kind==KOBJ_SEM){
            if(o->sem_count<=0) sys_futex(&o->sem_count,FUTEX_WAIT,0,pts,0,0);
        }
    }
}

EXPORT(WaitForMultipleObjects,u32)(u32 n,const u32*h,int all,u32 ms){
    if(!n||!h) return 0;
    if(n==1) return WaitForSingleObject(h[0],ms);
    u32 start = now_ms();
    for(;;){
        if(!all){
            for(u32 i=0;i<n;i++){
                KOBJ *o=kobj_get(h[i]);
                if(!o || try_acquire_kobj(o)) return i;
            }
        } else {
            int ok=1;
            for(u32 i=0;i<n;i++){
                KOBJ *o=kobj_get(h[i]);
                if(o){
                    if(o->kind==KOBJ_THREAD && o->state!=2){ ok=0; break; }
                    if(o->kind==KOBJ_EVENT && o->state==0){ ok=0; break; }
                    if(o->kind==KOBJ_SEM && o->sem_count<=0){ ok=0; break; }
                }
            }
            if(ok){
                for(u32 i=0;i<n;i++){
                    KOBJ *o=kobj_get(h[i]);
                    if(o) try_acquire_kobj(o);
                }
                return 0;
            }
        }
        if(ms==0) return 0x102u;
        if(ms!=0xFFFFFFFFu && (now_ms()-start)>=ms) return 0x102u;
        sys_nanosleep(0,1000000);
    }
}
EXPORT(WaitForMultipleObjectsEx,u32)(u32 n,const u32*h,int all,u32 ms,int alert){
    (void)alert; return WaitForMultipleObjects(n,h,all,ms);
}
EXPORT(WSAWaitForMultipleEvents,u32)(u32 n,const u32*h,int all,u32 ms,int alert){
    return WaitForMultipleObjectsEx(n,h,all,ms,alert);
}
EXPORT(ReleaseMutex,int)(u32 h){ (void)h; return 1; }
EXPORT(ResumeThread,u32)(u32 h){
    KOBJ *o=kobj_get(h);
    if(!o||o->kind!=KOBJ_THREAD) return 1;
    u32 prev=__sync_lock_test_and_set(&o->suspended,0);
    if(prev) sys_futex(&o->suspended,FUTEX_WAKE,1,0,0,0);
    return prev;
}
EXPORT(SuspendThread,u32)(u32 h){ (void)h; return 0; }
EXPORT(GetExitCodeThread,int)(u32 h,u32*code){
    KOBJ *o=kobj_get(h);
    if(!o||o->kind!=KOBJ_THREAD){ if(code)*code=0; return 1; }
    if(code) *code=(o->state==2)?o->exit_code:259u; /* STILL_ACTIVE */
    return 1;
}
EXPORT(TerminateThread,int)(u32 h,u32 code){ (void)h;(void)code; return 1; }
EXPORT(TerminateProcess,int)(u32 p,u32 code){ (void)p; putstr("[loader] TerminateProcess\n"); sys_exit((int)code); return 1; }
EXPORT(timeGetTime,u32)(void){ return GetTickCount(); }
EXPORT(CommandLineToArgvW,u32)(const u16*cmd,int*argc){
    static u16 buf[160]; static u32 argv[16];
    if(!cmd) cmd=cmdline_w();
    u32 n=0; while(cmd[n]&&n<159){ buf[n]=cmd[n]; n++; } buf[n]=0;
    u32 c=0,i=0;
    while(i<n&&c<15){
        while(i<n&&buf[i]==' ') i++;
        if(i>=n) break;
        argv[c++]=(u32)&buf[i];
        while(i<n&&buf[i]!=' ') i++;
        if(i<n) buf[i++]=0;
    }
    argv[c]=0; if(argc)*argc=(int)c;
    return (u32)argv;
}
/* ADVAPI32: report "key not found" rather than a bogus success + null HKEY */
EXPORT(RegOpenKeyExA,long)(u32 root,const char*sub,u32 opt,u32 sam,void*out){
    (void)root;(void)sub;(void)opt;(void)sam; if(out)*(u32*)out=0; return 2; /* ERROR_FILE_NOT_FOUND */
}
EXPORT(RegOpenKeyExW,long)(u32 root,const u16*sub,u32 opt,u32 sam,void*out){
    (void)root;(void)sub;(void)opt;(void)sam; if(out)*(u32*)out=0; return 2;
}
EXPORT(RegQueryValueExA,long)(void*key,const char*name,u32*res,u32*type,void*data,u32*len){
    (void)key;(void)name;(void)res;(void)type;(void)data;(void)len; return 2;
}
EXPORT(RegCloseKey,long)(void*key){ (void)key; return 0; }
/* ole32 CoCreateInstance: Driver.exe uses this for CLSID_DirectSound8
 * ({3901cc3f-...}). Implement proper IDirectSound8 + IDirectSoundBuffer8
 * vtables with exact stdcall arities and backing audio buffer memory. */
typedef struct {
    void **vt;
    u32 ref;
    u8 *buf;
    u32 buf_sz;
    u32 start_ms;
    u32 playing,pcm;
} DSBUF_OBJ;

static u32 STDCALL dsb_QI(void*self,const void*riid,void**out){ (void)riid; if(out)*out=self; return 0; }
static u32 STDCALL dsb_AR(void*self){ DSBUF_OBJ*o=self; return ++o->ref; }
static u32 STDCALL dsb_REL(void*self){ DSBUF_OBJ*o=self; return o->ref?--o->ref:0; }
static u32 STDCALL dsb_GetCaps(void*self,u32*caps){ DSBUF_OBJ*o=self; if(caps){ caps[1]=0x18000; caps[2]=o->buf_sz; } return 0; }
static u32 STDCALL dsb_GetCurrentPosition(void*self,u32*play,u32*write){
    DSBUF_OBJ*o=self;
    u32 pos=0;
    if(o->playing && o->buf_sz){
        u32 ms=GetTickCount()-o->start_ms;
        pos=((ms*192u)%o->buf_sz)&~3u; /* 48 kHz stereo PCM */
    }
    if(play)*play=pos;
    if(write)*write=(pos+4096)%o->buf_sz;
    return 0;
}
static u32 STDCALL dsb_GetFormat(void*self,void*wf,u32 sz,u32*wr){ (void)self;(void)wf;(void)sz; if(wr)*wr=0; return 0; }
static u32 STDCALL dsb_GetVolume(void*self,s32*v){ (void)self; if(v)*v=0; return 0; }
static u32 STDCALL dsb_GetPan(void*self,s32*p){ (void)self; if(p)*p=0; return 0; }
static u32 STDCALL dsb_GetFrequency(void*self,u32*f){ (void)self; if(f)*f=48000; return 0; }
static u32 STDCALL dsb_GetStatus(void*self,u32*st){ DSBUF_OBJ*o=self; if(st)*st=o->playing?5:0; return 0; }
static u32 STDCALL dsb_Initialize(void*self,void*ds,void*desc){ (void)self;(void)ds;(void)desc; return 0; }
static u32 STDCALL dsb_Lock(void*self,u32 off,u32 bytes,void**p1,u32*b1,void**p2,u32*b2,u32 flags){
    DSBUF_OBJ*o=self;
    if(flags&2u) bytes=o->buf_sz; /* DSBLOCK_ENTIREBUFFER */
    if(!o->buf || !o->buf_sz || bytes>o->buf_sz) return 0x80004005u;
    off %= o->buf_sz;
    u32 first=o->buf_sz-off;
    if(first>=bytes){
        if(p1)*p1=o->buf+off; if(b1)*b1=bytes;
        if(p2)*p2=0; if(b2)*b2=0;
    } else {
        if(p1)*p1=o->buf+off; if(b1)*b1=first;
        if(p2)*p2=o->buf; if(b2)*b2=bytes-first;
    }
    return 0;
}
static u32 STDCALL dsb_Play(void*self,u32 res,u32 pri,u32 flags){
    (void)res;(void)pri;(void)flags;
    DSBUF_OBJ*o=self; o->playing=1; o->start_ms=GetTickCount(); return 0;
}
static u32 STDCALL dsb_SetCurrentPosition(void*self,u32 pos){ (void)self;(void)pos; return 0; }
static u32 STDCALL dsb_SetFormat(void*self,const void*wf){ (void)self;(void)wf; return 0; }
static u32 STDCALL dsb_SetVolume(void*self,s32 v){ (void)self;(void)v; return 0; }
static u32 STDCALL dsb_SetPan(void*self,s32 p){ (void)self;(void)p; return 0; }
static u32 STDCALL dsb_SetFrequency(void*self,u32 f){ (void)self;(void)f; return 0; }
static u32 STDCALL dsb_Stop(void*self){ DSBUF_OBJ*o=self; o->playing=0; return 0; }
static u32 STDCALL dsb_Unlock(void*self,void*p1,u32 b1,void*p2,u32 b2){
    DSBUF_OBJ *b=self;
    if(audio_fd>=0&&b->pcm&&b->playing){
        if(p1&&b1)sys_write(audio_fd,p1,b1);
        if(p2&&b2)sys_write(audio_fd,p2,b2);
    }
    return 0; }
static u32 STDCALL dsb_Restore(void*self){ (void)self; return 0; }
static u32 STDCALL dsb_SetFX(void*self,u32 cnt,void*fx,u32*res){ (void)self;(void)cnt;(void)fx;(void)res; return 0; }
static u32 STDCALL dsb_AcquireResources(void*self,u32 fl,u32 cnt,u32*res){ (void)self;(void)fl;(void)cnt;(void)res; return 0; }
static u32 STDCALL dsb_GetObjectInPath(void*self,void*g,u32 idx,void*iid,void**out){ (void)self;(void)g;(void)idx;(void)iid; if(out)*out=0; return 0x80004005u; }

static void *g_dsbuf_vtbl[24] = {
    (void*)dsb_QI, (void*)dsb_AR, (void*)dsb_REL,
    (void*)dsb_GetCaps, (void*)dsb_GetCurrentPosition, (void*)dsb_GetFormat,
    (void*)dsb_GetVolume, (void*)dsb_GetPan, (void*)dsb_GetFrequency,
    (void*)dsb_GetStatus, (void*)dsb_Initialize, (void*)dsb_Lock,
    (void*)dsb_Play, (void*)dsb_SetCurrentPosition, (void*)dsb_SetFormat,
    (void*)dsb_SetVolume, (void*)dsb_SetPan, (void*)dsb_SetFrequency,
    (void*)dsb_Stop, (void*)dsb_Unlock, (void*)dsb_Restore,
    (void*)dsb_SetFX, (void*)dsb_AcquireResources, (void*)dsb_GetObjectInPath
};

static u32 STDCALL ds8_QI(void*self,const void*riid,void**out){ (void)riid; if(out)*out=self; return 0; }
static u32 STDCALL ds8_AR(void*self){ (void)self; return 1; }
static u32 STDCALL ds8_REL(void*self){ (void)self; return 0; }
static u32 STDCALL ds8_CreateSoundBuffer(void*self,const u32*desc,void**out,void*unk){
    (void)self;(void)unk;
    u32 sz=(desc && desc[2]) ? desc[2] : 65536;
    if(sz<4096) sz=4096;
    if(sz>4*1024*1024) sz=4*1024*1024;
    DSBUF_OBJ *b=(DSBUF_OBJ*)xalloc(sizeof(DSBUF_OBJ));
    if(!b) return 0x8007000Eu;
    memset_(b,0,sizeof(*b));
    if(desc&&desc[4]){
        const u16 *fmt=(const u16*)desc[4];
        b->pcm=fmt[0]==1&&fmt[1]==2&&fmt[2]==48000&&fmt[7]==16;
    }
    b->vt=g_dsbuf_vtbl; b->ref=1; b->buf_sz=sz;
    b->buf=(u8*)xalloc(sz);
    if(b->buf) memset_(b->buf,0,sz);
    if(out)*out=b;
    return 0;
}
static u32 STDCALL ds8_GetCaps(void*self,u32*caps){ (void)self; if(caps){ caps[1]=0xf1f; } return 0; }
static u32 STDCALL ds8_DupBuf(void*self,void*src,void**out){ (void)self;(void)src; if(out)*out=0; return 0x80004005u; }
static u32 STDCALL ds8_SetCoop(void*self,u32 hwnd,u32 lvl){ (void)self;(void)hwnd;(void)lvl; return 0; }
static u32 STDCALL ds8_Compact(void*self){ (void)self; return 0; }
static u32 STDCALL ds8_GetSpk(void*self,u32*cfg){ (void)self; if(cfg)*cfg=2; return 0; }
static u32 STDCALL ds8_SetSpk(void*self,u32 cfg){ (void)self;(void)cfg; return 0; }
static u32 STDCALL ds8_Init(void*self,void*guid){ (void)self;(void)guid; return 0; }
static u32 STDCALL ds8_VerifyCert(void*self,u32*cert){ (void)self; if(cert)*cert=1; return 0; }

static void *g_ds8_vtbl[12] = {
    (void*)ds8_QI, (void*)ds8_AR, (void*)ds8_REL,
    (void*)ds8_CreateSoundBuffer, (void*)ds8_GetCaps, (void*)ds8_DupBuf,
    (void*)ds8_SetCoop, (void*)ds8_Compact, (void*)ds8_GetSpk,
    (void*)ds8_SetSpk, (void*)ds8_Init, (void*)ds8_VerifyCert
};
static u32 g_ds8_obj[2];
static void *cc_object(void){
    g_ds8_obj[0]=(u32)g_ds8_vtbl;
    return g_ds8_obj;
}
EXPORT(CoCreateInstance,long)(u32 rclsid,u32 pUnkOuter,u32 dwClsContext,u32 riid,u32 ppv){
    (void)rclsid;(void)pUnkOuter;(void)dwClsContext;(void)riid;
    void*obj=cc_object();
    if(ppv)*(void**)ppv=obj;
    return 0; /* S_OK */
}
EXPORT(CoInitialize,long)(void*res){ (void)res; return 0; }
EXPORT(CoInitializeEx,long)(void*res,u32 coinit){ (void)res;(void)coinit; return 0; }
EXPORT(CoUninitialize,void)(void){ }
EXPORT(GlobalAlloc,u32)(u32 flags,u32 bytes){ return (u32)heap_alloc(bytes,(flags&0x40u)?8u:0u); }
EXPORT(GlobalFree,u32)(u32 mem){ (void)mem; return 0; }
EXPORT(LocalFree,u32)(u32 mem){ (void)mem; return 0; }
EXPORT(GlobalMemoryStatus,void)(u32*ms){
    if(!ms) return;
    ms[0]=32; ms[1]=25;
    ms[2]=0x7fffffffu; ms[3]=0x40000000u;
    ms[4]=0x7fffffffu; ms[5]=0x40000000u;
    ms[6]=0x7fffffffu; ms[7]=0x40000000u;
}
EXPORT(SetThreadPriority,int)(u32 h,int pri){ (void)h;(void)pri; return 1; }
EXPORT(GetAdaptersInfo,u32)(void*info,u32*len){ (void)info; if(len)*len=0; return 232; /* ERROR_NO_DATA */ }
EXPORT(GetAdaptersAddresses,u32)(u32 fam,u32 fl,void*res,void*addr,u32*len){ (void)fam;(void)fl;(void)res;(void)addr; if(len)*len=0; return 232; }
EXPORT(GetIfEntry,u32)(void*row){ (void)row; return 50; /* ERROR_NOT_SUPPORTED */ }
EXPORT(GetBestInterface,u32)(u32 dest,u32*idx){ (void)dest; if(idx)*idx=0; return 50; }
/* Winsock: ordinal implementations */
EXPORT(getaddrinfo,int)(void*host,void*service,void*hints,void**result){
    if(result)*result=0;
    return 11001; /* WSAHOST_NOT_FOUND in offline mode */
}
EXPORT(WSAStartup,int)(u16 ver,void*data){
    if(data){ memset_(data,0,400); u16*p=data; p[0]=ver?ver:0x202; p[1]=0x202; ((u16*)data)[2]=0; }
    putstr("[winsock] WSAStartup ok from "); puthex((u32)__builtin_return_address(0)); putstr("\n"); return 0;
}
EXPORT(WSACleanup,int)(void){ return 0; }
static volatile u32 g_wsa_err=10093;
EXPORT(WSAGetLastError,int)(void){ return (int)g_wsa_err; }
EXPORT(ws_WSASetLastError,void)(int e){ g_wsa_err=(u32)e; }
EXPORT(ws_gethostbyname,u32)(const char*h){ (void)h; g_wsa_err=11001; return 0; }
EXPORT(ws_gethostbyaddr,u32)(const char*a,int l,int t){ (void)a;(void)l;(void)t; g_wsa_err=11001; return 0; }
EXPORT(ws_gethostname,int)(char*b,int len){ if(b&&len>5){ const char*s="linux"; for(int i=0;i<6;i++)b[i]=s[i]; return 0; } return -1; }
static char g_inet_ntoa_buf[16]="0.0.0.0";
EXPORT(ws_inet_ntoa,char*)(u32 addr){ (void)addr; return g_inet_ntoa_buf; }
EXPORT(ws_inet_addr,u32)(const char*cp){
    if(!cp) return 0xFFFFFFFFu;
    u32 res=0, val=0; int parts=0, has_d=0;
    for(int i=0;;i++){
        char c=cp[i];
        if(c>='0'&&c<='9'){ val=val*10+(u32)(c-'0'); if(val>255)return 0xFFFFFFFFu; has_d=1; }
        else if(c=='.'||c==0){
            if(!has_d||parts>=4) return 0xFFFFFFFFu;
            res |= (val << (parts*8));
            parts++; val=0; has_d=0;
            if(c==0) break;
        } else return 0xFFFFFFFFu;
    }
    return parts==4 ? res : 0xFFFFFFFFu;
}
EXPORT(ws_htonl,u32)(u32 x){ return ((x&0xff)<<24)|((x&0xff00)<<8)|((x>>8)&0xff00)|((x>>24)&0xff); }
EXPORT(ws_htons,u16)(u16 x){ return (u16)((x<<8)|(x>>8)); }
EXPORT(ws_socket,u32)(int af,int ty,int pr){ (void)af;(void)ty;(void)pr; g_wsa_err=10047; return 0xFFFFFFFFu; }
EXPORT(ws_closesocket,int)(u32 s){ (void)s; return 0; }
static volatile u32 g_obj_next=0x500;
EXPORT(CreateIoCompletionPort,u32)(u32 file,u32 existing,u32 key,u32 threads){
    (void)file;(void)existing;(void)key;(void)threads; return __sync_fetch_and_add(&g_obj_next,1);
}
EXPORT(GetQueuedCompletionStatus,int)(u32 port,u32*bytes,u32*key,void**ov,u32 ms){
    (void)port;(void)ms; if(bytes)*bytes=0; if(key)*key=0; if(ov)*ov=0; return 0; /* timeout */
}
EXPORT(DebugBreak,void)(void){ putstr("[dbg] DebugBreak\n"); }
EXPORT(RaiseException,void)(u32 c,u32 f,u32 n,const u32*a){ (void)c;(void)f;(void)n;(void)a; putstr("[exc] RaiseException\n"); }

#include "uplay_thiscall.inc"

/* ---------------- import binding tables ---------------- */
typedef struct { const char* func; void* impl; } Bind;
static Bind g_binds[] = {
    {"Direct3DCreate9",(void*)Direct3DCreate9},{"D3DPERF_BeginEvent",(void*)D3DPERF_BeginEvent},{"D3DPERF_EndEvent",(void*)D3DPERF_EndEvent},
    {"D3DXGetShaderConstantTable",(void*)D3DXGetShaderConstantTable},{"D3DXCreateEffect",(void*)D3DXCreateEffect},{"D3DXCreateTexture",(void*)D3DXCreateTexture},
    {"D3DXCreateCubeTextureFromFileInMemoryEx",(void*)D3DXCreateCubeTextureFromFileInMemoryEx},{"D3DXCreateVolumeTextureFromFileInMemoryEx",(void*)D3DXCreateVolumeTextureFromFileInMemoryEx},
    {"D3DXSaveSurfaceToFileA",(void*)D3DXSaveSurfaceToFileA},
    {"GetDFEngine",(void*)GetDFEngine},
    {"_BinkOpen@8",(void*)BinkOpen},{"_BinkClose@4",(void*)BinkClose},{"_BinkDoFrame@4",(void*)BinkDoFrame},{"_BinkNextFrame@4",(void*)BinkNextFrame},
    {"_BinkWait@4",(void*)BinkWait},{"_BinkShouldSkip@4",(void*)BinkShouldSkip},{"_BinkGoto@12",(void*)BinkGoto},{"_BinkPause@8",(void*)BinkPause},
    {"_BinkCopyToBuffer@28",(void*)BinkCopyToBuffer},{"_BinkSetVolume@12",(void*)BinkSetVolume},{"_BinkSetSoundOnOff@8",(void*)BinkSetSoundOnOff},
    {"_BinkSetVideoOnOff@8",(void*)BinkSetVideoOnOff},{"_BinkSetSoundSystem@8",(void*)BinkSetSoundSystem},{"_BinkSetSoundTrack@8",(void*)BinkSetSoundTrack},
    {"_BinkSetMemory@8",(void*)BinkSetMemory},{"_BinkSetIOSize@4",(void*)BinkSetIOSize},{"_BinkGetRealtime@12",(void*)BinkGetRealtime},
    {"_BinkGetTrackID@8",(void*)BinkGetTrackID},{"_BinkGetPlatformInfo@8",(void*)BinkGetPlatformInfo},{"_BinkGetFrameBuffersInfo@8",(void*)BinkGetFrameBuffersInfo},
    {"_BinkRegisterFrameBuffers@8",(void*)BinkRegisterFrameBuffers},{"_BinkStartAsyncThread@8",(void*)BinkStartAsyncThread},
    {"_BinkRequestStopAsyncThread@4",(void*)BinkRequestStopAsyncThread},{"_BinkWaitStopAsyncThread@4",(void*)BinkWaitStopAsyncThread},
    {"_BinkFreeGlobals@0",(void*)BinkFreeGlobals},{"_BinkOpenDirectSound@4",(void*)BinkOpenDirectSound},
    {"_BinkDoFrameAsync@12",(void*)BinkDoFrameAsync},{"_BinkDoFrameAsyncWait@8",(void*)BinkDoFrameAsyncWait},
    {"XInputGetState",(void*)XInputGetState},{"XInputSetState",(void*)XInputSetState},{"XInputGetCapabilities",(void*)XInputGetCapabilities},{"XInputEnable",(void*)XInputEnable},
    {"XINPUT1_3.dll|#2",(void*)XInputGetState},{"XINPUT1_3.dll|#3",(void*)XInputSetState},{"XINPUT1_3.dll|#4",(void*)XInputGetCapabilities},
    {"DirectSoundCreate",(void*)DirectSoundCreate},{"DSOUND.dll|#11",(void*)DirectSoundCreate},
    {"DirectSoundEnumerateA",(void*)DirectSoundEnumerateA},{"DirectSoundEnumerateW",(void*)DirectSoundEnumerateW},
    {"DirectSoundCaptureCreate",(void*)DirectSoundCaptureCreate},
    {"DirectInput8Create",(void*)DirectInput8Create},{"DirectDrawCreateEx",(void*)DirectDrawCreateEx},
    {"CoCreateInstance",(void*)CoCreateInstance},
    /* Uplay DRM strip: mangled PE import names -> readable implementations */
    {"??0OrbitClient@orbitclient@mg@@QAE@XZ",(void*)uplay_ctor},
    {"??1OrbitClient@orbitclient@mg@@QAE@XZ",(void*)uplay_dtor},
    {"?StartLauncher@OrbitClient@orbitclient@mg@@QAE_NIIPBD0@Z",(void*)uplay_start},
    {"?Update@OrbitClient@orbitclient@mg@@QAEXXZ",(void*)uplay_update},
    {"?GetInstallationErrorString@OrbitClient@orbitclient@mg@@QAEPAGPBD@Z",(void*)uplay_errstr},
    {"?GetInstallationErrorNum@OrbitClient@orbitclient@mg@@QAEIXZ",(void*)uplay_errnum},
    {"?GetLoginDetails@OrbitClient@orbitclient@mg@@QAEXIPAVIGetLoginDetailsListener@23@@Z",(void*)uplay_login},
    {"?GetRequestUniqueId@OrbitClient@orbitclient@mg@@QAEIXZ",(void*)uplay_reqid},
    {"?GetSavegameList@OrbitClient@orbitclient@mg@@QAEXIPAVIGetSavegameListListener@23@I@Z",(void*)uplay_savelist},
    {"?RemoveSavegame@OrbitClient@orbitclient@mg@@QAEXIPAVIRemoveSavegameListener@23@II@Z",(void*)uplay_removesave},
    {"?GetSize@SavegameInfo@orbitclient@mg@@QAEIXZ",(void*)uplay_sg_size},
    {"?GetSavegameId@SavegameInfo@orbitclient@mg@@QAEIXZ",(void*)uplay_sg_id},
    {"?GetProductId@SavegameInfo@orbitclient@mg@@QAEIXZ",(void*)uplay_sg_product},
    {"?GetName@SavegameInfo@orbitclient@mg@@QAEPBGXZ",(void*)uplay_sg_name},
    {"getaddrinfo",(void*)getaddrinfo},{"WS2_32.dll|#115",(void*)WSAStartup},{"WS2_32.dll|#116",(void*)WSACleanup},
    {"WS2_32.dll|#111",(void*)WSAGetLastError},{"WS2_32.dll|#112",(void*)ws_WSASetLastError},
    {"WS2_32.dll|#51",(void*)ws_gethostbyaddr},{"WS2_32.dll|#52",(void*)ws_gethostbyname},{"WS2_32.dll|#57",(void*)ws_gethostname},
    {"WS2_32.dll|#12",(void*)ws_inet_ntoa},{"WS2_32.dll|#11",(void*)ws_inet_addr},
    {"WS2_32.dll|#8",(void*)ws_htonl},{"WS2_32.dll|#9",(void*)ws_htons},
    {"WS2_32.dll|#14",(void*)ws_htonl},{"WS2_32.dll|#15",(void*)ws_htons},
    {"WS2_32.dll|#23",(void*)ws_socket},{"WS2_32.dll|#3",(void*)ws_closesocket},
    {"GetLastError",(void*)GetLastError},{"SetLastError",(void*)SetLastError},{"GetProcessHeap",(void*)GetProcessHeap},
    {"GetModuleHandleA",(void*)GetModuleHandleA},{"GetModuleHandleW",(void*)GetModuleHandleW},{"GetVersion",(void*)GetVersion},
    {"GetTickCount",(void*)GetTickCount},{"Sleep",(void*)Sleep},{"ExitProcess",(void*)ExitProcess},{"GetCurrentProcess",(void*)GetCurrentProcess},
    {"GetCurrentProcessId",(void*)GetCurrentProcessId},{"GetCurrentThreadId",(void*)GetCurrentThreadId},
    {"FindFirstFileA",(void*)FindFirstFileA},{"FindNextFileA",(void*)FindNextFileA},{"FindClose",(void*)FindClose},
    {"InitializeCriticalSection",(void*)InitializeCriticalSection},{"EnterCriticalSection",(void*)EnterCriticalSection},
    {"LeaveCriticalSection",(void*)LeaveCriticalSection},{"DeleteCriticalSection",(void*)DeleteCriticalSection},
    {"SetUnhandledExceptionFilter",(void*)SetUnhandledExceptionFilter},{"QueryPerformanceCounter",(void*)QueryPerformanceCounter},
    {"QueryPerformanceFrequency",(void*)QueryPerformanceFrequency},{"GetSystemTimeAsFileTime",(void*)GetSystemTimeAsFileTime},
    {"IsProcessorFeaturePresent",(void*)IsProcessorFeaturePresent},{"EncodePointer",(void*)EncodePointer},{"DecodePointer",(void*)DecodePointer},
    {"InterlockedIncrement",(void*)InterlockedIncrement},{"InterlockedDecrement",(void*)InterlockedDecrement},{"InterlockedExchange",(void*)InterlockedExchange},
    {"TlsAlloc",(void*)TlsAlloc},{"TlsFree",(void*)TlsFree},{"TlsGetValue",(void*)TlsGetValue},{"TlsSetValue",(void*)TlsSetValue},
    {"VirtualAlloc",(void*)VirtualAlloc},{"VirtualFree",(void*)VirtualFree},{"VirtualProtect",(void*)VirtualProtect},
    {"HeapCreate",(void*)HeapCreate},{"HeapDestroy",(void*)HeapDestroy},{"HeapAlloc",(void*)HeapAlloc},{"HeapFree",(void*)HeapFree},
    {"HeapSize",(void*)HeapSize},{"HeapReAlloc",(void*)HeapReAlloc},{"HeapSetInformation",(void*)HeapSetInformation},{"GetStartupInfoA",(void*)GetStartupInfoA},
    {"GetCommandLineA",(void*)GetCommandLineA},{"GetCommandLineW",(void*)GetCommandLineW},{"GetModuleFileNameA",(void*)GetModuleFileNameA},
    {"FreeLibrary",(void*)FreeLibrary},{"FlushInstructionCache",(void*)FlushInstructionCache},{"GetEnvironmentStrings",(void*)GetEnvironmentStrings},
    {"GetEnvironmentStringsW",(void*)GetEnvironmentStringsW},{"FreeEnvironmentStringsA",(void*)FreeEnvironmentStringsA},
    {"FreeEnvironmentStringsW",(void*)FreeEnvironmentStringsW},{"RtlUnwind",(void*)RtlUnwind},{"GetProcAddress",(void*)GetProcAddress},
    {0,0}
};

__attribute__((used))
static void missing_api(const char *name, u32 ra){
    static u32 budget = 400;
    if(budget){ budget--; putstr("[api] "); putstr(name); putstr(" ra=0x"); puthex(ra); putstr("\n"); }
}

#include "imports_gen.h"

static void *find_bind(const char*name){
    for(u32 i=0; g_binds[i].func; i++) if(strcmp_(g_binds[i].func,name)==0) return g_binds[i].impl;
    for(u32 i=0; g_hand_imports[i].func; i++) if(strcmp_(g_hand_imports[i].func,name)==0) return g_hand_imports[i].impl;
    for(u32 i=0; g_gen_imports[i].func; i++) if(strcmp_(g_gen_imports[i].func,name)==0) return g_gen_imports[i].impl;
    return 0;
}

/* trap stub generator: each missing import gets a stub that prints and exits. */
static void __attribute__((stdcall)) trap_common(const char*name){
    putstr("\n[loader] UNIMPLEMENTED IMPORT: "); putstr(name); putstr("\n");
    sys_exit(42);
}
static u8 *g_stub_ptr=0; static u32 g_stub_left=0;
static u8 *make_trap(const char*name){
    if(g_stub_left < 16){ g_stub_ptr=sys_mmap(0,65536,PROT_R|PROT_W|PROT_X,MAP_PRIV|MAP_ANON,-1,0); g_stub_left=65536; }
    u8*s=g_stub_ptr; g_stub_left-=16; g_stub_ptr+=16;
    /* push imm32(name); call trap_common */
    s[0]=0x68; *(u32*)(s+1)=(u32)name;
    s[5]=0xE8; *(u32*)(s+6)=(u32)((u8*)trap_common-(s+10));
    return s;
}

/* ---------------- loader ---------------- */
static const char *g_path="Driver.exe";

/* The global city package has a NONR reader but no graphics reader in
 * this configuration. Let the game's own MDXN streamer register its
 * geometry, materials and textures before regional references resolve.
 * This hook replaces only the tag lookup in the package setup loop. */
static u32 __attribute__((thiscall)) package_tag(u32 *reader,u32 i){
    u32 tag=reader[i*4+2];
    if(tag==0x4e58444d){
        u32 *provider=(u32*)((u8*)reader+0x5b7c-0x558);
        if(!*provider){
            u32 mem=(u32)xalloc(128);
            if(!mem)sys_exit(2);
            *provider=((u32(__attribute__((thiscall))*)(u32))0xbb9700)(mem);
            putstr("[world] enabled city graphics streaming\n");
        }
    }
    return tag;
}
static int load_and_run(void){
    long fd=sys_open(g_path,0,0);
    if(fd<0){ putstr("[loader] cannot open "); putstr(g_path); putstr("\n"); return 1; }
    u8 hdr[4096]; long hn=sys_read(fd,hdr,sizeof hdr); (void)hn;
    DOS*dos=(DOS*)hdr; if(dos->e_magic!=0x5A4D){putstr("[loader] not MZ\n");return 2;}
    u8*pe=hdr+dos->e_lfanew; if(*(u32*)pe!=0x00004550){putstr("[loader] not PE\n");return 2;}
    COFF*coff=(COFF*)(pe+4); OPT*o=(OPT*)(pe+24);
    SECTION*sec=(SECTION*)(pe+24+coff->SizeOpt);
    putstr("[loader] imagebase="); puthex(o->ImageBase); putstr(" size="); puthex(o->SizeImage); putstr(" entry="); puthex(o->EntryPoint); putstr("\n");

    /* map image at fixed base RWX */
    void*img=sys_mmap((void*)o->ImageBase,o->SizeImage,PROT_R|PROT_W|PROT_X,MAP_PRIV|MAP_ANON|MAP_FIXED,-1,0);
    if((u32)img >= 0xfffff001u || (u32)img!=o->ImageBase){ putstr("[loader] mmap image failed at "); puthex(o->ImageBase); putstr(" -> "); puthex((u32)img); putstr("\n"); return 3; }
    g_base=(u8*)o->ImageBase;
    memcpy_(g_base,hdr,o->SizeHeaders<sizeof hdr?o->SizeHeaders:sizeof hdr);

    /* copy sections */
    for(u32 i=0;i<coff->NumberOfSections;i++){
        SECTION*s=&sec[i];
        if(s->RSize && s->RPtr){
            sys_lseek(fd,(long)s->RPtr,0); long got=0; u8*dst=g_base+s->VAddr;
            /* re-seek via pread-like: read sequentially */
            for(;;){ long r=sys_read(fd,dst+got,s->RSize-got); if(r<=0)break; got+=r; if(got>=(long)s->RSize)break; }
        }
    }
    sys_close(fd);
    putstr("[loader] sections mapped\n");

    /* imports */
    u32 imp_rva=o->DataDir[2], imp_sz=o->DataDir[3];
    u32 bound=0, missing=0;
    if(imp_rva){
        IMPORTDESC*d=(IMPORTDESC*)(g_base+imp_rva);
        for(; d->NameRva; d++){
            char*dll=(char*)(g_base+d->NameRva);
            u32 ilt=d->OrigFirstThunk?d->OrigFirstThunk:d->FirstThunk;
            u32*thunks=(u32*)(g_base+(ilt?ilt:d->FirstThunk));
            u32*iat=(u32*)(g_base+d->FirstThunk);
            putstr("[loader]  "); putstr(dll); putstr("\n");
            for(u32 k=0; thunks[k]; k++){
                u32 val=thunks[k]; char nm[128]; char key[192];
                if(val&0x80000000){
                    u32 ord=val&0xffff; u32 p=0;
                    nm[p++]='#'; char d[12]; u32 dn=0;
                    if(!ord) d[dn++]='0';
                    while(ord){ d[dn++]='0'+ord%10; ord/=10; }
                    while(dn) nm[p++]=d[--dn];
                    nm[p]=0;
                } else {
                    const char*src=(const char*)(g_base+val+2); u32 p=0;
                    while(src[p] && p<127){ nm[p]=src[p]; p++; } nm[p]=0;
                }
                /* key = "dll|name" so ordinals from different DLLs don't clash */
                { u32 p=0; const char*dl=dll; while(*dl && p<120) key[p++]=*dl++;
                  key[p++]='|'; for(u32 q=0; nm[q] && p<190; q++) key[p++]=nm[q]; key[p]=0; }
                void*impl = (nm[0]=='#') ? find_bind(key) : find_bind(nm);
                if(!impl) impl = (nm[0]=='#') ? find_bind(nm) : find_bind(key);
                if(impl){ iat[k]=(u32)impl; bound++; }
                else { u8*stub=make_trap(nm); iat[k]=(u32)stub; missing++; }
            }
        }
    }
    putstr("[loader] IAT bound="); putdec(bound); putstr(" unresolved="); putdec(missing); putstr("\n");

    setup_tls();

    /* call TLS callbacks (DLL_PROCESS_ATTACH = 1) */
    u32 tls_rva=o->DataDir[18], tls_sz=o->DataDir[19];
    if(tls_rva){
        TLSDIR*t=(TLSDIR*)(g_base+tls_rva);
        /* PE static TLS: allocate an index + a zeroed template copy, as the
         * Windows loader does, so __declspec(thread) reads resolve. */
        u32 idx=1; u32 sz=t->EndRaw>t->StartRaw?t->EndRaw-t->StartRaw:0;
        g_pe_tls_start=t->StartRaw; g_pe_tls_sz=sz; g_pe_tls_zf=t->ZeroFill; g_pe_tls_idx=idx;
        if(sz || t->ZeroFill){ u8*blk=xalloc(sz+t->ZeroFill); if(blk){ memset_(blk,0,sz+t->ZeroFill); if(sz) memcpy_(blk,(void*)t->StartRaw,sz); g_tls[idx]=(u32)blk; if(g_tlsarr)g_tlsarr[idx]=(u32)blk; } } /* wire static TLS slot into TEB->ThreadLocalStoragePointer so fs:0x2c[index] resolves */
        if(t->IndexAddr) *(u32*)t->IndexAddr=idx;
        putstr("[loader] TLS index="); putdec(idx); putstr(" size="); putdec(sz); putstr("\n");
        if(t->Callbacks){
            void**cb=(void**)(g_base+t->Callbacks);
            for(; *cb; cb++){ void(__attribute__((stdcall)) *f)(void*,u32,void*)=(void*) *cb; putstr("[loader] TLS callback\n"); f((void*)g_base,1,0); }
        }
    }

    /* Offline play: skip networking init (0xcf3a20) that strncpys into
     * null buffers in a zeroed socket/context object. WSAStartup/inet_ntoa
     * are stubbed; returning success here lets init continue. */
    *(u8*)(0xcf3a20)=0xb0; *(u8*)(0xcf3a20+1)=0x01; *(u8*)(0xcf3a20+2)=0xc3; /* mov al,1; ret */

    /* Driver.exe 1.04, verify call target and constructor before binding. */
    if(*(u8*)0x8579a3!=0xe8 || *(u32*)0x8579a4!=0x8fb340-0x8579a8 ||
       *(u32*)0xbb9700!=0xf18b5653 || *(u32*)0xbb970b!=0xe98440 ||
       *(u32*)0x7baa2c!=0xe2e038 || *(u32*)0x7baa4e!=0xf2dd88){
        putstr("[loader] unsupported city streamer or Shift camera build\n");
        return 1;
    }
    *(u32*)0x8579a4=(u32)package_tag-0x8579a8;
    putstr("[loader] jumping to entry point "); puthex((u32)(g_base+o->EntryPoint)); putstr("\n");

    void(__attribute__((stdcall)) *entry)(void)=(void*)(g_base+o->EntryPoint);
    entry();
    putstr("[loader] entry returned\n");
    return 0;
}

static volatile u32 g_crash_lock = 0;
static void crash_handler(int sig, u32 *info, u8 *uc){
    spin_lock(&g_crash_lock);
    u32 *sc = (u32*)(uc + 0x14);
    u32 fault_addr = info ? info[3] : 0;
    u32 edi = sc[4], esi = sc[5], ebp = sc[6], esp = sc[7];
    u32 ebx = sc[8], edx = sc[9], ecx = sc[10], eax = sc[11];
    u32 eip = sc[14];
    u32 uesp = sc[17];
    putstr("\n[CRASH] sig="); putdec(sig);
    putstr(" tid="); putdec((u32)sys_gettid());
    putstr(" addr="); puthex(fault_addr);
    putstr(" eip="); puthex(eip);
    putstr(" esp="); puthex(uesp ? uesp : esp);
    putstr(" ebp="); puthex(ebp);
    putstr("\n[CRASH] eax="); puthex(eax);
    putstr(" ebx="); puthex(ebx);
    putstr(" ecx="); puthex(ecx);
    putstr(" edx="); puthex(edx);
    putstr(" esi="); puthex(esi);
    putstr(" edi="); puthex(edi);
    putstr("\n[CRASH] stack:");
    u32 sp = uesp ? uesp : esp;
    if(sp >= 0x10000u && sp < 0xffff0000u){
        for(int i=0;i<32;i++){ if((i&7)==0) putstr("\n "); putstr(" "); puthex(((u32*)sp)[i]); }
        putstr("\n[CRASH] code_ra:");
        for(int i=0;i<512;i++){
            u32 v=((u32*)sp)[i];
            if(v>=0x00401000u && v<0x01000000u){ putstr(" "); puthex(v); }
        }
    }
    putstr("\n[CRASH] bytes@eip:");
    if(eip >= 0x10000u && eip < 0xffff0000u){
        for(int i=-16;i<16;i++){ putstr(" "); puthex(((u8*)eip)[i]); }
    }
    putstr("\n[CRASH] maps:\n");
    {
        long mfd=sys_open("/proc/self/maps",0,0);
        if(mfd>=0){
            char mb[1024]; long mn;
            while((mn=sys_read(mfd,mb,sizeof mb))>0) sys_write(2,mb,mn);
            sys_close(mfd);
        }
    }
    putstr("\n");
    sys_exit(128 + sig);
}

static void install_crash_handlers(void){
    struct { void *handler; u32 flags; void *restorer; u32 mask[2]; } sa;
    memset_(&sa, 0, sizeof(sa));
    sa.handler = (void*)crash_handler;
    sa.flags = 4; /* SA_SIGINFO */
    int sigs[4] = {11, 4, 8, 7}; /* SIGSEGV, SIGILL, SIGFPE, SIGBUS */
    for(int i=0;i<4;i++){
        long r;
        __asm__ volatile("int $0x80":"=a"(r):"a"(174),"b"(sigs[i]),"c"(&sa),"d"(0),"S"(8):"memory");
        (void)r;
    }
}

void _start(void){
    putstr("=== Driver: San Francisco — native PE32 loader/bridge ===\n");
    movie_player=movie_handshake();
    u32 signature=0,args[]={1,(u32)&signature,4,0x40};
    if(sc3(102,10,(long)args,0)==4)
        graphics=signature==0x324c4744?2:signature==0x314c4744;
    if(graphics==2&&sys_read(1,&checkpoint_fd,4)!=4)sys_exit(1);
    install_crash_handlers();
    int rc=load_and_run();
    putstr("[loader] done rc="); putdec(rc); putstr("\n");
    sys_exit(rc);
}
