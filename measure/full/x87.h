#pragma once
// At PC=53 the significand fits in binary64. Keep the exponent separately
// when necessary, including before rounding on an eventual FST(P).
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
static inline void fx_push(CPU*c,FX x){
    c->fsw=(c->fsw&~FSW_C1)|x.flags;
    if(x.flags&FX_IE)x.bits|=FX_Q;
    c->top=(c->top-1)&7;
    fx_write(c,0,x);
}
static inline void fx_swap(CPU*c,unsigned n){
    FX x=fx_reg(c,0),y=fx_reg(c,n);
    fx_write(c,n,x);fx_write(c,0,y);
    c->fsw&=~FSW_C1;
}
// Split a nonzero finite value into a 53-bit integer and unbiased exponent.
static inline FXBits fx_mant(FX x,int *e){
    int exp=(x.bits>>52)&2047;
    FXBits m=x.bits&FX_FRAC;
    if(exp){*e=exp-1023+x.extra;return m|FX_ONE;}
    int shift=__builtin_clzll(m)-11;
    *e=-1022-shift+x.extra;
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
static inline double fx_unit(FXBits m,unsigned twice){
    return fx_double(((FXBits)(1023+twice)<<52)|(m&FX_FRAC));
}
static inline FX fx_finish(CPU*c,double value,int exp,FXBits sign,int direction){
    // Positive direction means the rounded magnitude exceeds the exact one.
    if(direction)c->fsw|=FX_PE|(direction>0?FSW_C1:0);
    FXBits bits=fx_bits(value);
    exp+=(int)(bits>>52)-1023;
    if(exp>16383 || exp< -16382)fault(c->eip,(U)exp,UNSUPPORTED);
    if(exp>=-1022 && exp<=1023)
        return (FX){sign|((FXBits)(exp+1023)<<52)|(bits&FX_FRAC),0,0};
    return (FX){sign|(UINT64_C(1023)<<52)|(bits&FX_FRAC),exp,0};
}
static inline FX fx_root(CPU*c,FX x){
    c->fsw&=~FSW_C1;
    FXBits mag=x.bits&~FX_SIGN;
    if(!mag || mag>FX_INF || x.bits==FX_INF)return x;
    if(x.bits&FX_SIGN){
        c->fsw|=FX_IE;
        return (FX){FX_SIGN|FX_INF|FX_Q,0,0};
    }
    int exp;
    FXBits m=fx_mant(x,&exp);
    unsigned odd=(unsigned)exp&1;
    double r=__builtin_sqrt(fx_unit(m,odd));
    FXBits q=(fx_bits(r)&FX_FRAC)|FX_ONE;
    return fx_finish(c,r,(exp-(int)odd)/2,0,fx_product(q,q,m,52+odd));
}
static inline FX fx_div(CPU*c,FX n,FX d){
    c->fsw&=~FSW_C1;
    FXBits a=n.bits&~FX_SIGN,b=d.bits&~FX_SIGN,sign=(n.bits^d.bits)&FX_SIGN;
    if(a>FX_INF || b>FX_INF){
        c->fsw|=(n.flags|d.flags)&FX_IE;
        // Choose the greater significand before quieting a memory SNaN.
        FX x=(a>b || (a==b && !(n.bits&FX_SIGN)))?n:d;
        x.bits|=FX_Q;
        return x;
    }
    if((!a && !b) || (a==FX_INF && b==FX_INF)){
        c->fsw|=FX_IE;
        return (FX){FX_SIGN|FX_INF|FX_Q,0,0};
    }
    if(!b && a!=FX_INF){
        c->fsw|=FX_ZE;
        return (FX){sign|FX_INF,0,0};
    }
    c->fsw|=n.flags|d.flags;
    if(a==FX_INF)return (FX){sign|FX_INF,0,0};
    if(!a || b==FX_INF)return (FX){sign,0,0};
    int ea,eb;
    FXBits ma=fx_mant(n,&ea),mb=fx_mant(d,&eb);
    unsigned twice=ma<mb;
    double r=fx_unit(ma,twice)/fx_unit(mb,0);
    FXBits q=(fx_bits(r)&FX_FRAC)|FX_ONE;
    return fx_finish(c,r,ea-eb-(int)twice,sign,fx_product(q,mb,ma,52+twice));
}
// Store with round-to-nearest-even. Tininess alone does not signal UE.
static inline FXBits fx_store(CPU*c,FX x,unsigned width){
    c->fsw&=~FSW_C1;
    unsigned frac=width==32?23:52;
    int bias=width==32?127:1023;
    FXBits sign=(x.bits>>63)<<(width-1),mag=x.bits&~FX_SIGN;
    FXBits inf=(FXBits)(bias*2+1)<<frac;
    if(!mag)return sign;
    if(mag>=FX_INF)return sign|inf|((x.bits&FX_FRAC)>>(52-frac));
    if(width==64 && !x.extra)return x.bits;
    int exp;
    FXBits m=fx_mant(x,&exp);
    int biased=exp+bias;
    int shift=52-(int)frac+(biased<=0?1-biased:0);
    FXBits q=m;
    if(shift>0){
        q=shift>53?0:m>>shift;
        FXBits lost=m-(shift>53?0:q<<shift);
        if(lost){
            c->fsw|=FX_PE;
            FXBits half=shift>53?FX_ONE*2:UINT64_C(1)<<(shift-1);
            if(lost>half || (lost==half && (q&1))){q++;c->fsw|=FSW_C1;}
            // x87 detects tininess after rounding to the destination
            // precision with an unbounded exponent. The subnormal shift
            // can then round a tiny value up to the first normal encoding.
            FXBits threshold=2*FX_ONE-((UINT64_C(1)<<(52-frac))>>1);
            if(biased<0 || (biased==0 && m<threshold))c->fsw|=FX_UE;
        }
    }
    // Check before packing. The extended exponent may exceed even the
    // storage available above the binary64 fraction in this integer.
    if(biased>2*bias)q=inf;
    else if(biased>0)q+=(FXBits)(biased-1)<<frac;
    if(q>=inf){c->fsw|=FX_OE|FX_PE|FSW_C1;q=inf;}
    return sign|q;
}
// Other precision and rounding modes retain the existing MIT arithmetic.
// A consumer without exponent support must not silently read a scaled value.
static inline double *fx_plain(CPU*c,unsigned n){
    U slot=(c->top+n)&7;
    if(fx_exponents(c)[slot])fault(c->eip,slot,UNSUPPORTED);
    return &c->st[slot];
}
static inline void fx_sqrt_op(CPU*c){
    if((c->fcw&0xf00)==0x200)fx_write(c,0,fx_root(c,fx_reg(c,0)));
    else{
        double *p=fx_plain(c,0),x=*p;
        *p=X87R(x87_r1(x,__builtin_sqrt(x)));
    }
}
static inline void fx_div_op(CPU*c,unsigned dst,FX other,int reverse){
    FX left=fx_reg(c,dst);
    if((c->fcw&0xf00)==0x200){
        fx_write(c,dst,reverse?fx_div(c,other,left):fx_div(c,left,other));
    }else{
        if(other.extra)fault(c->eip,dst,UNSUPPORTED);
        double *p=fx_plain(c,dst),a=*p,b=fx_double(other.bits);
        *p=X87R2(a,b,reverse?b/a:a/b);
    }
}
static inline FXBits fx_store_op(CPU*c,unsigned w){
    if((c->fcw&0xf00)==0x200)return fx_store(c,fx_reg(c,0),w);
    double x=*fx_plain(c,0);
    if(w==64)return fx_bits(x);
    float f=(float)x;U bits;__builtin_memcpy(&bits,&f,4);return bits;
}
#undef ST
#define ST(n) (*fx_plain(c,(n)))
#undef FPUSH
#define FPUSH(v) fx_push(c,(FX){fx_bits((double)(v)),0,0})
#define FX_INIT() do{memset(c->st,0,sizeof c->st);memset(fx_exponents(c),0,sizeof(int)*8);c->top=0;c->fcw=0x037f;c->fsw=0;}while(0)
#define FX_REG(n) fx_reg(c,n)
#define FX_PUSH(v) fx_push(c,v)
#define FX_COPY(n) do{fx_write(c,n,fx_reg(c,0));c->fsw&=~FSW_C1;}while(0)
#define FX_SWAP(n) fx_swap(c,n)
#define FX_STORE(w) fx_store_op(c,w)
#define FX_ROOT() fx_sqrt_op(c)
#define FX_DIV(n,x,r) fx_div_op(c,n,x,r)
