#pragma once
// A zero sidecar denotes an exact binary64 value. Otherwise the upper
// signed bits hold the unbiased exponent and the low 11 bits complete
// the 64-bit significand. Changing the control word never rounds a slot.
typedef uint64_t FXBits;
enum { FX_IE=1, FX_DE=2, FX_ZE=4, FX_OE=8, FX_UE=16, FX_PE=32 };
#define FX_SIGN (UINT64_C(1)<<63)
#define FX_ONE (UINT64_C(1)<<52)
#define FX_INF (UINT64_C(2047)<<52)
#define FX_Q (FX_ONE>>1)
#define FX_FRAC (FX_ONE-1)
typedef struct {FXBits bits; int extra; unsigned flags;} FX;
static inline FXBits fx_bits(double x){
    FXBits b; __builtin_memcpy(&b,&x,8); return b;
}
static inline double fx_double(FXBits b){
    double x; __builtin_memcpy(&x,&b,8); return x;
}
static inline FX fx_unpack(FXBits v,unsigned width){
    unsigned frac=width==32?23:52, max=width==32?255:2047;
    unsigned exp=(v>>frac)&max;
    FXBits sign=(v>>(width-1))<<63;
    FXBits mant=(v&((UINT64_C(1)<<frac)-1))<<(52-frac);
    unsigned flags=0;
    if(!exp){
        if(!mant)return (FX){sign,0,0};
        flags=FX_DE;
        if(width==64)return (FX){v,0,flags};
        int shift=__builtin_clzll(mant)-11;
        mant=(mant<<shift)&FX_FRAC;
        exp=1023-126-shift;
    }else if(exp==max){
        exp=2047;
        if(mant && !(mant&FX_Q))flags=FX_IE;
    }else if(width==32)exp+=1023-127;
    return (FX){sign|((FXBits)exp<<52)|mant,0,flags};
}
static inline int *fx_exponents(CPU*c){
    // All generated operations receive the initial CPU member of Thread.
    return ((Thread*)c)->x87_exp;
}
static inline FX fx_reg(CPU*c,unsigned n){
    U i=(c->top+n)&7;
    return (FX){fx_bits(c->st[i]),fx_exponents(c)[i],0};
}
static inline void fx_write(CPU*c,unsigned n,FX x){
    U i=(c->top+n)&7;
    c->st[i]=fx_double(x.bits);
    fx_exponents(c)[i]=x.extra;
}
static inline void fx_cancel(CPU*c){
    ((Thread*)c)->rounding.kind=0;
    c->fsw&=~FSW_C1;
}
static inline void fx_push(CPU*c,FX x){
    fx_cancel(c);
    c->fsw|=x.flags;
    if(x.flags&FX_IE)x.bits|=FX_Q;
    c->top=(c->top-1)&7;
    ((Thread*)c)->x87_busy|=1u<<c->top;
    fx_write(c,0,x);
}
static inline void fx_swap(CPU*c,unsigned n){
    FX x=fx_reg(c,0),y=fx_reg(c,n);
    fx_write(c,n,x);fx_write(c,0,y);
    fx_cancel(c);
}
// Split a nonzero finite value into a 53-bit integer and unbiased exponent.
static inline FXBits fx_mant(FX x,int *e){
    int exp=(x.bits>>52)&2047;
    FXBits m=x.bits&FX_FRAC;
    if(exp){*e=exp-1023+(x.extra>>11);return m|FX_ONE;}
    int shift=__builtin_clzll(m)-11;
    *e=-1022-shift;
    return m<<shift;
}
// Compare the exact product a*b to m*2^shift. Two 27-bit limbs avoid
// relying on host long double, an FMA or a compiler-specific 128-bit type.
static inline int fx_product(FXBits a,FXBits b,FXBits m,unsigned shift){
    const FXBits mask=(UINT64_C(1)<<27)-1;
    FXBits ah=a>>27,al=a&mask,bh=b>>27,bl=b&mask;
    FXBits cross=ah*bl+bh*al;
    FXBits low=al*bl+((cross&mask)<<27);
    FXBits high=ah*bh+(cross>>27)+(low>>54);
    const FXBits lower=(UINT64_C(1)<<54)-1;
    FXBits target=m>>(54-shift);
    if(high!=target)return high>target?1:-1;
    low&=lower;
    FXBits rest=(m<<shift)&lower;
    return (low>rest)-(low<rest);
}
// The saved input significands and the rounded result completely determine
// the direction. Division normalizes by an extra bit when ma < mb, and
// square root normalizes by the parity of its input exponent.
enum { FX_SQRT=1, FX_QUOTIENT=2, FX_ADD, FX_SUB, FX_MUL, FX_ROUNDED };
static inline void fx_defer(CPU*c,unsigned kind,FXBits a,FXBits b,FXBits q){
    ((Thread*)c)->rounding=(PendingC1){a,b,q,kind};
}
static inline FXBits fx_sig(FXBits x){return (x&FX_FRAC)|FX_ONE;}
static inline unsigned fx_shift(PendingC1 p){
    return 52+(p.kind==FX_SQRT ? !((p.a>>52)&1) : (p.a&FX_FRAC)<(p.b&FX_FRAC));
}
static inline void fx_precision(CPU*c){
    PendingC1 p=((Thread*)c)->rounding;
    FXBits q=fx_sig(p.q),b=p.kind==FX_SQRT?q:fx_sig(p.b);
    unsigned shift=fx_shift(p),zeros=__builtin_ctzll(q);
    // Exact equality only. If the low bits cannot vanish no wide
    // multiplication or direction comparison is needed.
    if(zeros+__builtin_ctzll(b)<shift ||
       (q>>zeros)*(b>>(shift-zeros))!=fx_sig(p.a))
        c->fsw|=FX_PE;
}
static inline void fx_record(CPU*c,unsigned kind,FXBits a,FXBits b,FXBits q){
    fx_defer(c,kind,a,b,q);
    if(!(c->fsw&FX_PE))fx_precision(c);
}
static inline uint16_t fx_status(CPU*c){
    PendingC1 p=((Thread*)c)->rounding;
    if(p.kind==FX_ROUNDED){
        // The binary32 path saved the exact and rounded magnitudes.
        fx_cancel(c);
        if(p.q>p.a)c->fsw|=FSW_C1;
    }else if(p.kind){
        FXBits q=fx_sig(p.q),b=p.kind==FX_SQRT?q:fx_sig(p.b);
        int up=fx_product(q,b,fx_sig(p.a),fx_shift(p))>0;
        fx_cancel(c);
        if(up)c->fsw|=FSW_C1;
    }
    return fsw_get(c);
}
// Keep the comparison separate from the flag writes. Fused bodies carry
// EFLAGS in locals, while alternate entry points write back to CPU.
U fx_order(CPU*,FX,FX,U);
#define FX_COMPARE_I(n,quiet) do{ \
    U order=fx_order(c,fx_reg(c,0),fx_reg(c,n),quiet); \
    RG_(cf)=order&1;RG_(pf)=order==3;RG_(zf)=order>>1; \
    RG_(of)=RG_(sf)=RG_(af)=0; \
}while(0)
void fx_soft(CPU*,U,FX,U,U);
FXBits fx_real_store(CPU*,U);
FXBits fx_integer_store(CPU*,U,U);
FX fx_integer_load(FXBits,U);
FX fx_extended_load(CPU*,U);
enum { FYL2X_87,FRNDINT_87,F2XM1_87,FSCALE_87,FLDLN2_87,FLDL2E_87 };
#ifdef X87_IMPLEMENTATION
#include "soft87.h"
#endif
static inline void fx_control(CPU*c,U word){
    // Reject reserved PC=01 and unmasked exceptions at the boundary.
    if((word&0x300)==0x100 || (word&63)!=63)fault(c->eip,word,UNSUPPORTED);
    c->fcw=(word&0x1f3f)|0x40;
}
// A consumer without exponent support must not silently read a scaled value.
static inline double *fx_plain(CPU*c,unsigned n){
    U slot=(c->top+n)&7;
    if(fx_exponents(c)[slot])fault(c->eip,slot,UNSUPPORTED);
    return &c->st[slot];
}
static inline int fx_normal(FXBits x){
    return (unsigned)((x>>52)&2047)-1<2046;
}
// Tiny values, NaNs, zero and overflow take the original scaled route.
// Protect the lower normal boundary, where double rounding to the least
// normal value may otherwise lose the extended quotient.
static inline int fx_safe_result(double r){
    return (unsigned)((fx_bits(r)>>52)&2047)-2<2045;
}
static inline void fx_sqrt_op(CPU*c){
    FX x=fx_reg(c,0);
    if(__builtin_expect((c->fcw&0xf00)==0x200 && !x.extra &&
                        !(x.bits&FX_SIGN) && fx_normal(x.bits),1)){
        double r=__builtin_sqrt(fx_double(x.bits));
        fx_record(c,FX_SQRT,x.bits,0,fx_bits(r));
        c->st[c->top]=r;
        return;
    }
    fx_soft(c,0,(FX){0},FX_SQRT,0);
}
static inline void fx_div_op(CPU*c,unsigned dst,FX other,int reverse){
    FX left=fx_reg(c,dst);
    if(__builtin_expect((c->fcw&0xf00)==0x200 && !(left.extra|other.extra|other.flags) &&
                        fx_normal(left.bits) && fx_normal(other.bits),1)){
        FXBits a=reverse?other.bits:left.bits,b=reverse?left.bits:other.bits;
        double r=fx_double(a)/fx_double(b);
        if(__builtin_expect(fx_safe_result(r),1)){
            fx_record(c,FX_QUOTIENT,a,b,fx_bits(r));
            c->st[(c->top+dst)&7]=r;
            return;
        }
    }
    fx_soft(c,dst,other,FX_QUOTIENT,reverse);
}
// A run contains straight-line operations on ST(0) with the same source
// addressing expression. A volatile operand is still read once per op.
// Re-entering at an interior PC always has a complete scalar route.
enum { FX_RUN_ROOT, FX_RUN_DIV, FX_RUN_REV };
static __attribute__((noinline,cold)) void fx_remainder(CPU*c,U kind,U addr,U count){
    while(count--){
        if(kind==FX_RUN_ROOT)fx_sqrt_op(c);
        else fx_div_op(c,0,fx_unpack(MR64(addr),64),kind==FX_RUN_REV);
    }
}
// If |log2(ST0)| <= 128 and each |log2(operand)| <= floor(768/n),
// even a full bit of rounding allowance per operation keeps every
// intermediate normal for n<=64. On failure, resume with the
// current raw operand, without rereading guest memory.
static inline U fx_outside(FXBits x,U limit){
    return ((U)(x>>52)&2047)-(1023-limit)>=2*limit;
}
static __attribute__((always_inline)) inline void fx_series(CPU*c,U kind,U addr,U count){
    U slot=c->top;
    double x=c->st[slot];
    if(__builtin_expect((c->fcw&0xf00)!=0x200 || !(c->fsw&FX_PE) ||
                        fx_exponents(c)[slot] || fx_outside(fx_bits(x),128) ||
                        (kind==FX_RUN_ROOT && x<0),0)){
        fx_remainder(c,kind,addr,count);
        return;
    }
    double a=0,b=0;
    if(kind==FX_RUN_ROOT){
        for(U j=0;j<count;j++){
            a=x;
            x=__builtin_sqrt(x);
        }
    }else{
#pragma clang loop unroll(full)
        for(U j=0;j<count;j++){
            FXBits bits=MR64(addr);
            if(__builtin_expect(fx_outside(bits,768/count),0)){
                c->st[slot]=x;
                fx_div_op(c,0,fx_unpack(bits,64),kind==FX_RUN_REV);
                fx_remainder(c,kind,addr,count-j-1);
                return;
            }
            double src=fx_double(bits);
            a=kind==FX_RUN_DIV?x:src;
            b=kind==FX_RUN_DIV?src:x;
            x=a/b;
        }
    }
    c->st[slot]=x;
    fx_defer(c,kind==FX_RUN_ROOT?FX_SQRT:FX_QUOTIENT,fx_bits(a),fx_bits(b),fx_bits(x));
}
#define FX_SERIES(k,a,n) fx_series(c,k,a,n)
static inline FXBits fx_store_op(CPU*c,unsigned w){
    if(w==64 && !fx_exponents(c)[c->top]){
        fx_cancel(c);
        return fx_bits(c->st[c->top]);
    }
    return fx_real_store(c,w);
}
static inline void fx_init(CPU*c){
    fx_cancel(c);
    memset(c->st,0,sizeof c->st);
    memset(fx_exponents(c),0,sizeof(int)*8);
    ((Thread*)c)->x87_busy=0;
    c->top=0;c->fcw=0x037f;c->fsw=0;
}
// Encode both normal and gradual-underflow results as actual tbytes.
static inline U fx_extended(CPU*c,U i,U addr,int store){
    FX x=fx_reg(c,i);
    int exp=0;
    FXBits mag=x.bits&~FX_SIGN,m=0;
    U tag=1;
    if(mag>=FX_INF){
        tag=2;exp=32767;m=fx_sig(x.bits)<<11;
    }else if(mag){
        tag=0;m=(fx_mant(x,&exp)<<11)|(x.extra&2047);
        exp+=16383;
        if(exp<=0){tag=2;m>>=1-exp;exp=0;}
    }
    if(store){
        MR64(addr)=m;
        MR16(addr+8)=exp|((x.bits>>48)&0x8000);
    }
    return tag;
}
// Protected-mode 32-bit environment. The flat guest currently has no
// segment selectors or tracked instruction/data pointers for the x87.
static inline void fx_save(CPU*c,U addr,int reset){
    U tags=0;
    for(U i=0;i<8;i++){
        unsigned slot=(c->top+i)&7;
        U tag=fx_extended(c,i,addr+28+10*i,reset);
        if(!(((Thread*)c)->x87_busy&(1u<<slot)))tag=3;
        tags|=tag<<(2*slot);
    }
    MR32(addr)=0xffff0000u|c->fcw;
    MR32(addr+4)=0xffff0000u|fx_status(c);
    MR32(addr+8)=0xffff0000u|tags;
    MR32(addr+12)=0;MR32(addr+16)=0;MR32(addr+20)=0;MR32(addr+24)=0xffff0000u;
    if(reset)fx_init(c);else c->fcw|=63;
}
#undef FPOP
#define FPOP() do{((Thread*)c)->x87_busy&=~(1u<<c->top);c->top=(c->top+1)&7;}while(0)
#undef ST
#define ST(n) (*fx_plain(c,(n)))
#undef FPUSH
#define FPUSH(v) fx_push(c,(FX){fx_bits((double)(v)),0,0})
#define FX_INIT() fx_init(c)
#define FX_CANCEL() fx_cancel(c)
#define FX_REG(n) fx_reg(c,n)
#define FX_PUSH(v) fx_push(c,v)
#define FX_COPY(n) do{fx_write(c,n,fx_reg(c,0));fx_cancel(c);}while(0)
// FCHS changes only the sign bit and clears C1, even on extended values.
#define FX_NEGATE() do{FX x=fx_reg(c,0);x.bits^=FX_SIGN;fx_write(c,0,x);fx_cancel(c);}while(0)
#define FX_ABS() do{FX x=fx_reg(c,0);x.bits&=~FX_SIGN;fx_write(c,0,x);fx_cancel(c);}while(0)
void fx_tangent(CPU*);
#define FX_TAN() fx_tangent(c)
void fx_exp_op(CPU*,U);
#define FX_EXP_OP(k) fx_exp_op(c,k)
void fx_trig(CPU*,U);
#define FX_TRIG(cosine) fx_trig(c,cosine)
void fx_examine(CPU*);
#define FX_EXAMINE() fx_examine(c)
void fx_reduce(CPU*,U);
#define FX_REMAINDER(nearest) fx_reduce(c,nearest)
#define FX_SWAP(n) fx_swap(c,n)
#define FX_STORE(w) fx_store_op(c,w)
#define FX_ROOT() fx_sqrt_op(c)
#define FX_DIV(n,x,r) fx_div_op(c,n,x,r)
#define FX_OP(n,x,k,r) fx_soft(c,n,x,k,r)
#define FX_CONTROL(w) fx_control(c,w)
#define FX_EXT_LOAD(a) fx_extended_load(c,a)
#define FX_EXT_STORE(a) do{fx_cancel(c);fx_extended(c,0,a,1);}while(0)
#define FX_INT_STORE(w,t) fx_integer_store(c,w,t)
