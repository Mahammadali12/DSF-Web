#pragma once
// Shared integer fallback for masked x87 arithmetic. A normalized intermediate
// has its leading one at bit 127. The least significant bit also records any
// nonzero discarded tail. Only the final rounding step consults PC and RC.
typedef unsigned _BitInt(128) Wide87;
#define HIGH87 ((Wide87)1<<127)
typedef struct { FXBits m; int e; } Magnitude87;
static Magnitude87 magnitude87(FX x){
    int e;
    FXBits m=fx_mant(x,&e);
    return (Magnitude87){(m<<11)|(x.extra&2047),e};
}
static FX pack87(FXBits sign,FXBits m,int e){
    if(!m)return (FX){sign};
    U leading=__builtin_clzll(m);
    m<<=leading;
    e-=leading;
    FXBits bits=sign|((m>>11)&FX_FRAC);
    if(!(m&2047) && e>=-1022 && e<=1023)
        return (FX){bits|((FXBits)(e+1023)<<52)};
    // Extra is zero only for an ordinary binary64 value. This encoding
    // preserves all 64 bits across FLDCW, stack moves, calls and saves.
    return (FX){bits|((FXBits)1023<<52),e*2048+(int)(m&2047)};
}
static Wide87 jam87(Wide87 v,U n){
    if(!n)return v;
    if(n>=128)return v!=0;
    return (v>>n)|((v<<(128-n))!=0);
}
static U increment87(U rc,FXBits sign,Wide87 q,Wide87 tail){
    if(!tail)return 0;
    if(!rc)return tail>HIGH87 || (tail==HIGH87 && (q&1));
    return rc==(sign?1:2);
}
// Round once at the requested precision, including gradual underflow.
// Return a normalized significand or a subnormal aligned at emin.
static Magnitude87 round87(CPU*c,FXBits sign,Wide87 v,int e,U p,int limit){
    U rc=(c->fcw>>10)&3;
    int emin=1-limit;
    int tiny=e<emin;
    if(tiny){
        // UE tests tininess after rounding with no exponent limit. The
        // value to be stored still rounds from the original exact bits.
        Wide87 q=v>>(128-p);
        tiny=e<emin-1 || q+increment87(rc,sign,q,v<<p)<((Wide87)1<<p);
        v=jam87(v,emin-e);
        e=emin;
    }
    Wide87 q=v>>(128-p),tail=v<<p;
    U up=increment87(rc,sign,q,tail);
    q+=up;
    if(q>>p){q>>=1;e++;}
    if(e>limit){
        U inf=rc==0 || rc==(sign?1:2);
        c->fsw|=FX_OE|FX_PE|(inf?FSW_C1:0);
        return inf?(Magnitude87){FX_SIGN,limit+1}:
                   (Magnitude87){UINT64_MAX<<(64-p),limit};
    }
    if(tail)c->fsw|=FX_PE|(up?FSW_C1:0)|(tiny?FX_UE:0);
    return (Magnitude87){(FXBits)q<<(64-p),e};
}
static FX result87(CPU*c,FXBits sign,Wide87 v,int e){
    U pc=(c->fcw>>8)&3;
    if(pc==1)fault(c->eip,c->fcw,UNSUPPORTED);
    Magnitude87 r=round87(c,sign,v,e,pc==0?24:pc==2?53:64,16383);
    if(r.e>16383)return (FX){sign|FX_INF};
    return pack87(sign,r.m,r.e);
}
static FX invalid87(CPU*c){
    c->fsw|=FX_IE;
    return (FX){FX_SIGN|FX_INF|FX_Q};
}
static FX plus87(CPU*c,FX a,FX b){
    FXBits sign=a.bits&FX_SIGN,other=b.bits&FX_SIGN;
    int sub=sign!=other;
    FXBits zero=((c->fcw>>10)&3)==1?FX_SIGN:0;
    if(!(a.bits&~FX_SIGN) && !(b.bits&~FX_SIGN))
        return (FX){sub?zero:sign};
    if(!(a.bits&~FX_SIGN) || !(b.bits&~FX_SIGN)){
        FX x=(a.bits&~FX_SIGN)?a:b;
        Magnitude87 m=magnitude87(x);
        return result87(c,x.bits&FX_SIGN,(Wide87)m.m<<64,m.e);
    }
    Magnitude87 x=magnitude87(a),y=magnitude87(b);
    if(x.e<y.e || (x.e==y.e && x.m<y.m)){
        Magnitude87 t=x;x=y;y=t;
        sign=other;
    }
    Wide87 lhs=(Wide87)x.m<<64,rhs=jam87((Wide87)y.m<<64,x.e-y.e);
    if(!sub){
        Wide87 sum=lhs+rhs;
        if(sum<lhs)return result87(c,sign,HIGH87|jam87(sum,1),x.e+1);
        return result87(c,sign,sum,x.e);
    }
    Wide87 diff=lhs-rhs;
    if(!diff)return (FX){zero};
    U n=(diff>>64)?__builtin_clzll((FXBits)(diff>>64)):64+__builtin_clzll((FXBits)diff);
    return result87(c,sign,diff<<n,x.e-(int)n);
}
// Approximate a normalized 64-bit significand using Wasm f64, then
// recover the low bits from an exact integer residual. The approximation
// never determines a rounding decision. Reject an out-of-range estimate
// before conversion (a value just below 2^64 can round up to 2^64).
static inline FXBits refine87(Wide87 n,double estimate,FXBits divisor){
    FXBits q=estimate>=0x1p64 ? UINT64_MAX : (FXBits)estimate;
    Wide87 delta=n-(Wide87)q*(divisor?divisor:q);
    double residual=(double)(int64_t)(delta>>64)*0x1p64+(double)(FXBits)delta;
    double correction=residual/(divisor?(double)divisor:2.0*(double)q);
    if(!(correction>=-65536.0 && correction<=65536.0))return 0;
    // Round the correction to a nearby integer. A one-unit overshoot
    // is fixed below. Larger errors take the original integer path.
    return q+((int)(correction+65536.5)-65536);
}
static FX quotient87(CPU*c,FXBits sign,Magnitude87 a,Magnitude87 b){
#ifndef DSF_REFERENCE_87
    U low=a.m<b.m;
    Wide87 n=(Wide87)a.m<<(63+low);
    double estimate=(double)a.m/(double)b.m*(low?0x1p64:0x1p63);
    FXBits guess=refine87(n,estimate,b.m);
    Wide87 product=(Wide87)guess*b.m;
    if(product>n){guess--;product-=b.m;}
    Wide87 r=n-product;
    // n = guess*b + r, 0 <= r < b uniquely determines floor(n/b).
    if(guess>=FX_SIGN && r<b.m){
        Wide87 twice=r<<1;
        Wide87 tail=(twice>=b.m?FX_SIGN:0)|(r && twice!=b.m);
        return result87(c,sign,((Wide87)guess<<64)|tail,a.e-b.e-(int)low);
    }
#endif
    // Restoring division keeps a remainder strictly less than b. Generate
    // the guard bit from twice the final remainder and retain sticky.
    int e=a.e-b.e;
    FXBits rem=a.m;
    if(rem<b.m){rem+=rem;e--;}
    rem-=b.m;
    FXBits q=1;
    for(U j=0;j<63;j++){
        U take=(rem>>63) || (rem<<1)>=b.m;
        rem=(rem<<1)-(take?b.m:0);
        q=(q<<1)|take;
    }
    Wide87 twice=(Wide87)rem<<1;
    Wide87 tail=(twice>=b.m?FX_SIGN:0)|(rem && twice!=b.m);
    return result87(c,sign,((Wide87)q<<64)|tail,e);
}
static FX root87(CPU*c,Magnitude87 a){
    // Integer square root of a 127- or 128-bit radicand. With q=floor(sqrt),
    // the fractional part exceeds 1/2 exactly when the remainder exceeds q.
    U odd=(U)a.e&1;
    Wide87 rem=(Wide87)a.m<<(63+odd),q=0;
#ifndef DSF_REFERENCE_87
    double estimate=__builtin_sqrt((double)a.m*(odd?0x1p64:0x1p63));
    FXBits guess=refine87(rem,estimate,0);
    Wide87 square=(Wide87)guess*guess;
    if(square>rem){square-=(Wide87)2*guess-1;guess--;}
    Wide87 r=rem-square;
    // Exact certificate: guess^2 <= rem < (guess+1)^2.
    if(guess>=FX_SIGN && r<=(Wide87)2*guess){
        Wide87 tail=(r>guess?FX_SIGN:0)|(r!=0);
        return result87(c,0,((Wide87)guess<<64)|tail,(a.e-(int)odd)/2);
    }
#endif
    for(Wide87 bit=(Wide87)1<<126;bit;bit>>=2){
        Wide87 trial=q+bit;
        q>>=1;
        if(rem>=trial){rem-=trial;q+=bit;}
    }
    Wide87 tail=(rem>q?FX_SIGN:0)|(rem!=0);
    return result87(c,0,(q<<64)|tail,(a.e-(int)odd)/2);
}
static FX arithmetic87(CPU*c,FX a,FX b,U op){
    FXBits x=a.bits&~FX_SIGN,y=b.bits&~FX_SIGN;
    FXBits sign=(a.bits^b.bits)&FX_SIGN;
    if(x>FX_INF || y>FX_INF){
        c->fsw|=(a.flags|b.flags)&FX_IE;
        FX z=(x>y || (x==y && !(a.bits&FX_SIGN)))?a:b;
        z.bits|=FX_Q;
        return z;
    }
    if(op==FX_QUOTIENT && !y && x && x!=FX_INF){
        c->fsw|=FX_ZE;
        return (FX){sign|FX_INF};
    }
    // Invalid square root takes priority over a denormal register operand.
    if(op==FX_SQRT && x && (a.bits&FX_SIGN))return invalid87(c);
    c->fsw|=a.flags|b.flags;
    if((a.extra>>11)<-16382 || (b.extra>>11)<-16382)c->fsw|=FX_DE;
    if(op==FX_SQRT){
        if(!x)return a;
        if(x==FX_INF)return a;
        return root87(c,magnitude87(a));
    }
    if(op==FX_ADD || op==FX_SUB){
        if(op==FX_SUB)b.bits^=FX_SIGN;
        if(x==FX_INF && y==FX_INF && ((a.bits^b.bits)&FX_SIGN))return invalid87(c);
        if(x==FX_INF)return a;
        if(y==FX_INF)return b;
        return plus87(c,a,b);
    }
    if(op==FX_QUOTIENT){
        if((!x && !y) || (x==FX_INF && y==FX_INF))return invalid87(c);
        if(x==FX_INF)return (FX){sign|FX_INF};
        if(!x || y==FX_INF)return (FX){sign};
        return quotient87(c,sign,magnitude87(a),magnitude87(b));
    }
    if((!x && y==FX_INF) || (!y && x==FX_INF))return invalid87(c);
    if(x==FX_INF || y==FX_INF)return (FX){sign|FX_INF};
    if(!x || !y)return (FX){sign};
    Magnitude87 left=magnitude87(a),right=magnitude87(b);
    Wide87 product=(Wide87)left.m*right.m;
    U high=(product>>127)!=0;
    return result87(c,sign,high?product:product<<1,left.e+right.e+(int)high);
}
// Prove binary32 representability from the original bits, before any
// conversion. Reject scaled registers, zeros, subnormals and specials.
static inline int normal32_87(FX x){
    U exp=(x.bits>>52)&2047;
    return !(x.extra|x.flags) && exp-(1023-126)<254 &&
           !(x.bits&((UINT64_C(1)<<29)-1));
}
static inline int single87(CPU*c,U dst,FX a,FX b,U op){
    if(!normal32_87(a) || (op!=FX_SQRT && !normal32_87(b)))return 0;
    double x=fx_double(a.bits),y=fx_double(b.bits),q;
    int ea=(a.bits>>52)&2047,eb=(b.bits>>52)&2047;
    if(op==FX_SQRT || op==FX_QUOTIENT){
        // Positive normal square roots are interior. A normalized quotient
        // has exponent ea-eb or ea-eb-1 before a possible rounding carry.
        if(op==FX_SQRT){
            if(a.bits&FX_SIGN)return 0;
            q=__builtin_sqrtf((float)x);
        }else{
            if(ea-eb < -124 || ea-eb > 125)return 0;
            q=(float)x/(float)y;
        }
        // Same exact product tests as the double path, with the binary32
        // result widened exactly. Direction remains lazy, PE is sticky.
        fx_record(c,op,a.bits,b.bits,fx_bits(q));
    }else{
        // 24x24 products need at most 48 bits. Aligned add/subtract with
        // distance <=28 needs at most 24+28+1 bits including carry.
        double exact;
        if(op==FX_MUL)exact=x*y;
        else{
            if(ea-eb < -28 || ea-eb > 28)return 0;
            exact=op==FX_ADD?x+y:x-y;
        }
        U e=(fx_bits(exact)>>52)&2047;
        if(e-(1023-125)>250)return 0;
        q=(float)exact;
        if(!(c->fsw&FX_PE) && exact!=q)c->fsw|=FX_PE;
        fx_defer(c,FX_ROUNDED,fx_bits(exact)&~FX_SIGN,0,fx_bits(q)&~FX_SIGN);
    }
    // The destination passed normal32_87, so its extra bits are zero.
    c->st[(c->top+dst)&7]=q;
    return 1;
}
void fx_soft(CPU*c,U dst,FX other,U op,U reverse){
    FX left=fx_reg(c,dst),a=reverse?other:left,b=reverse?left:other;
    if((c->fcw&0xf3f)==0x3f && single87(c,dst,a,b,op))return;
    fx_cancel(c);
    fx_write(c,dst,arithmetic87(c,a,b,op));
}
FXBits fx_real_store(CPU*c,U w){
    fx_cancel(c);
    FX x=fx_reg(c,0);
    U frac=w==32?23:52;
    int bias=w==32?127:1023;
    FXBits sign=(x.bits>>63)<<(w-1),mag=x.bits&~FX_SIGN;
    FXBits inf=(FXBits)(2*bias+1)<<frac;
    if(!mag)return sign;
    if(mag>=FX_INF)return sign|inf|((mag&FX_FRAC)>>(52-frac));
    Magnitude87 a=magnitude87(x);
    Magnitude87 r=round87(c,x.bits&FX_SIGN,(Wide87)a.m<<64,a.e,frac+1,bias);
    if(r.e>bias)return sign|inf;
    return sign|(((FXBits)(r.e+bias-1)<<frac)+(r.m>>(63-frac)));
}
FXBits fx_integer_store(CPU*c,U w,U truncate){
    fx_cancel(c);
    FX x=fx_reg(c,0);
    FXBits mag=x.bits&~FX_SIGN,sign=x.bits&FX_SIGN;
    FXBits limit=UINT64_C(1)<<(w-1);
    if(!mag)return 0;
    if(mag>=FX_INF)goto invalid;
    Magnitude87 a=magnitude87(x);
    if(a.e>=(int)w)goto invalid;
    Wide87 q=a.e<0?0:a.m>>(63-a.e);
    Wide87 tail=a.e<0?jam87((Wide87)a.m<<64,-1-a.e):
                a.e==63?0:(Wide87)a.m<<(65+a.e);
    U up=increment87(truncate?3:(c->fcw>>10)&3,sign,q,tail);
    q+=up;
    if(q>limit || (!sign && q==limit))goto invalid;
    if(tail)c->fsw|=FX_PE|(up?FSW_C1:0);
    return sign?-(FXBits)q:(FXBits)q;
invalid:
    c->fsw|=FX_IE;
    return limit;
}
FX fx_integer_load(FXBits bits,U width){
    FXBits high=UINT64_C(1)<<(width-1);
    FXBits sign=bits&high?FX_SIGN:0;
    FXBits mag=sign?(-bits)&(high*2-1):bits;
    return pack87(sign,mag,63);
}
FX fx_extended_load(CPU*c,U addr){
    FXBits m=MR64(addr);
    U se=MR16(addr+8),exp=se&32767;
    FXBits sign=(FXBits)(se>>15)<<63;
    if((m>>63)!=(exp!=0))fault(c->eip,se,UNSUPPORTED);
    if(exp==32767){
        if((m&2047) || (m!=FX_SIGN && !(m&(FX_SIGN>>1))))fault(c->eip,se,UNSUPPORTED);
        return (FX){sign|FX_INF|((m>>11)&FX_FRAC)};
    }
    return pack87(sign,m,exp?(int)exp-16383:-16382);
}

// Greater, less, equal, unordered map to 0, 1, 2, 3. Preserve all 64
// significand bits even when either operand is outside binary64 range.
U fx_order(CPU*c,FX a,FX b,U quiet){
    fx_cancel(c);
    FXBits x=a.bits&~FX_SIGN,y=b.bits&~FX_SIGN;
    if(x>FX_INF || y>FX_INF){
        if(!quiet || (x>FX_INF && !(x&FX_Q)) || (y>FX_INF && !(y&FX_Q)))c->fsw|=FX_IE;
        return 3;
    }
    if(!x && !y)return 2;
    U neg=a.bits>>63;
    if((a.bits^b.bits)&FX_SIGN)return neg;
    if(!x || !y || x==FX_INF || y==FX_INF)
        return x==y?2:((x<y)^neg);
    Magnitude87 m=magnitude87(a),n=magnitude87(b);
    if(m.e!=n.e)return (m.e<n.e)^neg;
    return m.m==n.m?2:((m.m<n.m)^neg);
}

// Audio cutoff angles are below 2 radians. Compute sine and cosine in
// fixed point (104 fractional bits), then round their ratio to a 64-bit
// significand. Keeping the quotient extended matters near pi/2.
static Wide87 mul104(Wide87 a,Wide87 b){
    Wide87 mask=((Wide87)1<<52)-1;
    Wide87 ah=a>>52,bh=b>>52,al=a&mask,bl=b&mask;
    return ah*bh+((ah*bl+al*bh+((al*bl)>>52))>>52);
}
static void sincos104(Magnitude87 m,Wide87 *sine,Wide87 *cosine){
    Wide87 z=(Wide87)m.m<<(41+m.e),square=mul104(z,z);
    Wide87 sn=z,cs=(Wide87)1<<104,s=sn,k=cs;
    for(U i=2;s||k;i+=2){
        s=mul104(s,square)/(i*(i+1));
        k=mul104(k,square)/(i*(i-1));
        if(i&2){sn-=s;cs-=k;}else{sn+=s;cs+=k;}
    }
    *sine=sn;*cosine=cs;
}
static FX tangent87(CPU*c,FX x){
    FXBits sign=x.bits&FX_SIGN,mag=x.bits&~FX_SIGN;
    if(!mag || mag>FX_INF)return x;
    if(mag==FX_INF)return invalid87(c);
    Magnitude87 m=magnitude87(x);
    if(m.e>=1){
        // Retain the existing libm path for ordinary larger arguments.
        // An extended input outside the tested range must still stop.
        if(x.extra)fault(c->eip,c->top,UNSUPPORTED);
        return (FX){fx_bits(tan(fx_double(x.bits)))};
    }
    c->fsw|=FX_PE;
    if(m.e < -32)return x;
    Wide87 sn,cs;
    sincos104(m,&sn,&cs);
    if(cs&HIGH87){sign^=FX_SIGN;cs=-cs;}
    if(!cs || !sn)fault(c->eip,c->top,UNSUPPORTED);
    int exp=0;
    while(sn<cs){sn<<=1;exp--;}
    while(sn>=2*cs){cs<<=1;exp++;}
    Wide87 q=0;
    for(U i=0;i<65;i++){
        q<<=1;
        if(sn>=cs){q++;sn-=cs;}
        sn<<=1;
    }
    Magnitude87 r=round87(c,sign,(q<<63)|(sn!=0),exp,64,16383);
    return pack87(sign,r.m,r.e);
}
void fx_tangent(CPU*c){
    FX x=fx_reg(c,0);
    fx_cancel(c);
    c->fsw&=~FSW_C2;
    if((x.bits&~FX_SIGN)<FX_INF && (x.bits&~FX_SIGN) && magnitude87(x).e>=63){
        c->fsw|=FSW_C2;
        return;
    }
    FX result=tangent87(c,x);
    U up=c->fsw&FSW_C1;
    fx_write(c,0,result);
    fx_push(c,(FX){fx_bits(1.0)});
    c->fsw|=up;
}

static const Wide87 one104=(Wide87)1<<104;
static const Wide87 ln104=((Wide87)0xb17217f7d1ULL<<64)|0xcf79abc9e3b39804ULL;
static const Wide87 loge104=((Wide87)0x171547652b8ULL<<64)|0x2fe1777d0ffda0d2ULL;

static FX from104(CPU*c,FXBits sign,Wide87 v,int scale){
    if(!v)return (FX){sign};
    U n=(v>>64)?__builtin_clzll((FXBits)(v>>64)):64+__builtin_clzll((FXBits)v);
    Magnitude87 r=round87(c,sign,v<<n,23-(int)n+scale,64,16383);
    return pack87(sign,r.m,r.e);
}
// Evaluate ln(m) = 2 atanh((m-1)/(m+1)) on [0.75,1.5].
// Reducing on both sides of 1 avoids cancellation for x just below 1.
static FX log2_87(CPU*c,FX x){
    Magnitude87 m=magnitude87(x);
    Wide87 unit=FX_SIGN;
    if(m.m>0xc000000000000000ULL){unit<<=1;m.e++;}
    U below=m.m<unit;
    Wide87 a=below?unit-m.m:m.m-unit,b=unit+m.m,z=0;
    for(U i=0;i<104;i++){
        a<<=1;z<<=1;
        if(a>=b){a-=b;z++;}
    }
    Wide87 square=mul104(z,z),sum=0;
    for(U i=1;z;i+=2){sum+=z/i;z=mul104(z,square);}
    Wide87 frac=mul104(sum*2,loge104);
    Wide87 v=(Wide87)m.e*one104+(below?-frac:frac);
    U negative=(v&HIGH87)!=0;
    if(frac)c->fsw|=FX_PE;
    return from104(c,negative?FX_SIGN:0,negative?-v:v,0);
}
// Compute exp(x ln 2)-1 without subtracting nearly equal values.
static FX expm1_87(CPU*c,FX x){
    FXBits sign=x.bits&FX_SIGN;
    if(!(x.bits&~FX_SIGN))return x;
    Magnitude87 m=magnitude87(x);
    if(m.e>0 || (m.e==0 && m.m!=FX_SIGN))fault(c->eip,c->top,UNSUPPORTED);
    if(!m.e)return (FX){sign|((FXBits)(sign?1022:1023)<<52)};
    Wide87 v=mul104((Wide87)m.m<<41,ln104);
    c->fsw|=FX_PE;
    if(m.e < -70)return from104(c,sign,v,m.e);
    Wide87 z=v>>(-m.e),term=v,sum=v;
    for(U i=2;term;i++){
        term=mul104(term,z)/i;
        if(sign && !(i&1))sum-=term;else sum+=term;
    }
    return from104(c,sign,sum,m.e);
}
void fx_exp_op(CPU*c,U op){
    fx_cancel(c);
    if(op==FLDLN2_87 || op==FLDL2E_87){
        U status=c->fsw;
        FX x=from104(c,0,op==FLDLN2_87?ln104:loge104,0);
        c->fsw=status;
        fx_push(c,x);
        return;
    }
    FX a=fx_reg(c,0),b=fx_reg(c,1);
    FXBits mag=a.bits&~FX_SIGN;
    if(mag>=FX_INF)fault(c->eip,c->top,UNSUPPORTED);
    if(op==FRNDINT_87){
        if(!mag || magnitude87(a).e>=63)return;
        FX result=fx_integer_load(fx_integer_store(c,64,0),64);
        if(!result.bits)result.bits=a.bits&FX_SIGN;
        fx_write(c,0,result);
    }else if(op==F2XM1_87){
        fx_write(c,0,expm1_87(c,a));
    }else if(op==FYL2X_87){
        if(!mag || (a.bits&FX_SIGN))fault(c->eip,c->top,UNSUPPORTED);
        U cw=c->fcw;
        c->fcw|=0x300;
        FX l=log2_87(c,a);
        fx_write(c,1,arithmetic87(c,b,l,FX_MUL));
        c->fcw=cw;
        ((Thread*)c)->x87_busy&=~(1u<<c->top);
        c->top=(c->top+1)&7;
    }else{
        if(!mag || !(b.bits&~FX_SIGN))return;
        if((b.bits&~FX_SIGN)>=FX_INF)fault(c->eip,c->top,UNSUPPORTED);
        Magnitude87 m=magnitude87(a),n=magnitude87(b);
        if(n.e<0)return;
        if(n.e>=15)fault(c->eip,c->top,UNSUPPORTED);
        int shift=n.m>>(63-n.e);
        m.e+=(b.bits&FX_SIGN)?-shift:shift;
        Magnitude87 r=round87(c,a.bits&FX_SIGN,(Wide87)m.m<<64,m.e,64,16383);
        fx_write(c,0,r.e>16383?(FX){(a.bits&FX_SIGN)|FX_INF}:pack87(a.bits&FX_SIGN,r.m,r.e));
    }
}

// Signed sine and cosine share the same series as the tangent above.
// An audio filter evaluates cos(2*pi*f/sampleRate) up to Nyquist.
void fx_trig(CPU*c,U cosine){
    FX x=fx_reg(c,0);
    FXBits mag=x.bits&~FX_SIGN;
    fx_cancel(c);
    c->fsw&=~FSW_C2;
    if(mag>FX_INF)return;
    if(mag==FX_INF){fx_write(c,0,invalid87(c));return;}
    if(!mag){if(cosine)fx_write(c,0,(FX){fx_bits(1.0)});return;}
    Magnitude87 m=magnitude87(x);
    if(m.e>=63){c->fsw|=FSW_C2;return;}
    if(m.e>=2){
        if(x.extra)fault(c->eip,c->top,UNSUPPORTED);
        double v=fx_double(x.bits);
        fx_write(c,0,(FX){fx_bits(cosine?cos(v):sin(v))});
        return;
    }
    c->fsw|=FX_PE;
    if(m.e < -32){if(cosine)fx_write(c,0,(FX){fx_bits(1.0)});return;}
    Wide87 sn,cs;
    sincos104(m,&sn,&cs);
    Wide87 v=cosine?cs:sn;
    FXBits sign=cosine?0:x.bits&FX_SIGN;
    if(v&HIGH87){sign^=FX_SIGN;v=-v;}
    fx_write(c,0,from104(c,sign,v,0));
}

// FXAM reports the x87 class, including empty and extended subnormal.
// A binary64 subnormal loaded by FLD is normal in the x87 register file.
void fx_examine(CPU*c){
    FX x=fx_reg(c,0);
    FXBits mag=x.bits&~FX_SIGN;
    fx_cancel(c);
    c->fsw&=~(FSW_C0|FSW_C2|FSW_C3);
    if(x.bits&FX_SIGN)c->fsw|=FSW_C1;
    if(!(((Thread*)c)->x87_busy&(1u<<c->top)))c->fsw|=FSW_C3|FSW_C0;
    else if(!mag)c->fsw|=FSW_C3;
    else if(mag>FX_INF)c->fsw|=FSW_C0;
    else if(mag==FX_INF)c->fsw|=FSW_C2|FSW_C0;
    else c->fsw|=FSW_C2|(magnitude87(x).e < -16382?FSW_C3:0);
}

// One FPREM/FPREM1 step, including partial reductions. A large exponent
// difference leaves C2 set so the original guest can repeat the instruction.
void fx_reduce(CPU*c,U nearest){
    FX a=fx_reg(c,0),b=fx_reg(c,1);
    FXBits x=a.bits&~FX_SIGN,y=b.bits&~FX_SIGN,sign=a.bits&FX_SIGN;
    fx_cancel(c);
    c->fsw&=~(FSW_C0|FSW_C2|FSW_C3);
    if(x>FX_INF || y>FX_INF){
        fx_write(c,0,arithmetic87(c,a,b,FX_ADD));
        return;
    }
    if(x==FX_INF || !y){fx_write(c,0,invalid87(c));return;}
    if(!x || y==FX_INF)return;
    Magnitude87 u=magnitude87(a),v=magnitude87(b);
    if(u.e < -16382 || v.e < -16382)c->fsw|=FX_DE;
    int d=u.e-v.e;
    if(d<0){
        if(nearest && d==-1 && u.m>v.m){
            fx_write(c,0,pack87(sign^FX_SIGN,2*v.m-u.m,u.e));
            c->fsw|=FSW_C1;
        }
        return;
    }
    U shift=d>=64?32+(d&31):d;
    Wide87 dividend=(Wide87)u.m<<shift;
    FXBits q=dividend/v.m,r=dividend%v.m;
    if(d>=64)c->fsw|=FSW_C2;
    else{
        if(nearest && (r>v.m-r || (r==v.m-r && (q&1)))){
            q++;r=v.m-r;sign^=FX_SIGN;
        }
        if(q&1)c->fsw|=FSW_C1;
        if(q&2)c->fsw|=FSW_C3;
        if(q&4)c->fsw|=FSW_C0;
    }
    fx_write(c,0,pack87(sign,r,u.e-(int)shift));
}
