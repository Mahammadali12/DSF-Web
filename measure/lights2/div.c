// Compiler helpers for the native i386 translation, no host CRT.
typedef unsigned long long Q;
Q __stdcall udiv64(Q,Q) __asm__("__aulldiv");
Q __stdcall sdiv64(Q,Q) __asm__("__alldiv");
Q __stdcall udiv64(Q a,Q b){
    if(!b)__builtin_trap();
    Q mask=1,q=0;
    while(b<=(a>>1)){b<<=1;mask<<=1;}
    do{
        if(a>=b){a-=b;q|=mask;}
        b>>=1;
    }while(mask>>=1);
    return q;
}
Q __stdcall sdiv64(Q a,Q b){
    Q q=udiv64(a>>63?-a:a,b>>63?-b:b);
    return (a^b)>>63?-q:q;
}
