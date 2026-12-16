/* uplay_thiscall.inc — MSVC thiscall wrappers for the OrbitClient /
 * SavegameInfo imports.  MSVC passes `this` in ECX and pops only the stack
 * arguments, so a plain stdcall stub would drift the caller's stack by 4 bytes
 * per call.  Each shim pushes ECX, calls a cdecl implementation, drops the
 * pushed `this`, then returns with the exact argument bytes.
 */
typedef unsigned int u32;

u32 cd_oc_ctor(void*self){ (void)self; return 1; }
void cd_oc_dtor(void*self){ (void)self; }
u32 cd_oc_start(void*self,u32 a,u32 b,const char*c,const char*d){ (void)self;(void)a;(void)b;(void)c;(void)d; return 1; }
void cd_oc_update(void*self){ (void)self; }
const u16 *cd_oc_errstr(void*self,const char*x){ (void)self;(void)x; static const u16 z[2]={0,0}; return z; }
u32 cd_oc_errnum(void*self){ (void)self; return 0; }
void cd_oc_login(void*self,u32 req,void*l){ (void)self;(void)req;(void)l; }
u32 cd_oc_reqid(void*self){ (void)self; static u32 n=1; return n++; }
void cd_oc_savelist(void*self,u32 req,void*l,u32 e){ (void)self;(void)req;(void)l;(void)e; }
void cd_oc_removesave(void*self,u32 req,void*l,u32 a,u32 b){ (void)self;(void)req;(void)l;(void)a;(void)b; }
u32 cd_sg_size(void*self){ (void)self; return 0; }
u32 cd_sg_id(void*self){ (void)self; return 0; }
u32 cd_sg_product(void*self){ (void)self; return 0; }
const u16 *cd_sg_name(void*self){ (void)self; static const u16 z[]={'s','l','o','t',0}; return z; }

extern void uplay_ctor(void);
extern void uplay_dtor(void);
extern void uplay_start(void);
extern void uplay_update(void);
extern void uplay_errstr(void);
extern void uplay_errnum(void);
extern void uplay_login(void);
extern void uplay_reqid(void);
extern void uplay_savelist(void);
extern void uplay_removesave(void);
extern void uplay_sg_size(void);
extern void uplay_sg_id(void);
extern void uplay_sg_product(void);
extern void uplay_sg_name(void);

#define THISCALL_STUB(sym, impl, nargs) \
    __asm__(".text\n.globl " #sym "\n.type " #sym ", @function\n" #sym ":\n" \
            " push %ecx\n call " #impl "\n add $4, %esp\n ret $" #nargs "\n" \
            ".size " #sym ", .-" #sym "\n");

THISCALL_STUB(uplay_ctor,    cd_oc_ctor,     0)
THISCALL_STUB(uplay_dtor,    cd_oc_dtor,     0)
THISCALL_STUB(uplay_start,   cd_oc_start,    16)
THISCALL_STUB(uplay_update,  cd_oc_update,   0)
THISCALL_STUB(uplay_errstr,  cd_oc_errstr,   4)
THISCALL_STUB(uplay_errnum,  cd_oc_errnum,   0)
THISCALL_STUB(uplay_login,   cd_oc_login,    8)
THISCALL_STUB(uplay_reqid,   cd_oc_reqid,    0)
THISCALL_STUB(uplay_savelist,cd_oc_savelist, 12)
THISCALL_STUB(uplay_removesave, cd_oc_removesave, 16)
THISCALL_STUB(uplay_sg_size,    cd_sg_size,    0)
THISCALL_STUB(uplay_sg_id,      cd_sg_id,      0)
THISCALL_STUB(uplay_sg_product, cd_sg_product, 0)
THISCALL_STUB(uplay_sg_name,    cd_sg_name,    0)
