.text
// Store all 80 bits directly in the first 10 bytes of the trace. The
// exponent and sign occupy the first field otherwise used for status.
.macro extended
    fnstsw word ptr [edx+14]
    fstp tbyte ptr [edx]
    endprobe
.endm
.macro binary name, op
begin \name
    load qword
    \op qword ptr [eax+8]
    finish qword
begin \name\()80
    fld qword ptr [eax]
    fnstsw word ptr [edx+10]
    \op qword ptr [eax+8]
    extended
begin \name\()32
    load dword
    \op dword ptr [eax+8]
    finish dword
.endm
binary add,fadd
binary sub,fsub
binary mul,fmul
binary quotient,fdiv
binary backward,fsubr
begin root80
    fld qword ptr [eax]
    fnstsw word ptr [edx+10]
    fsqrt
    extended
begin wide80
    fld qword ptr [eax]
    fmul qword ptr [eax+8]
    fnstsw word ptr [edx+10]
    fsqrt
    extended
begin mixed
    load qword
    fdiv qword ptr [eax+8]
    fnstsw word ptr [edx+10]
    fmul qword ptr [eax+8]
    fnstsw word ptr [edx+12]
    fsub qword ptr [eax]
    finish qword
begin switch87
    fldcw word ptr [eax]
    fnstcw word ptr [edx+8]
    endprobe
begin resume87
    fnstcw word ptr [edx+10]
    fadd qword ptr [eax]
    fnstsw word ptr [edx+12]
    fdiv qword ptr [eax+8]
    extended
begin begin87
    fld qword ptr [eax]
    fadd qword ptr [eax+8]
    endprobe
begin subtract87
    fsub qword ptr [eax]
    finish qword
begin narrow87
    fdiv qword ptr [eax]
    finish dword
begin extload
    fld tbyte ptr [eax]
    endprobe
begin extread
    extended
begin extsquare
    fmul st(0),st(0)
    extended
begin extroot
    fsqrt
    extended
begin extadd
    fadd st(0),st(0)
    extended
begin extdiv
    fdiv qword ptr [eax]
    extended
begin pops
    load qword
    fld qword ptr [eax+8]
    faddp st(1),st(0)
    fnstsw word ptr [edx+10]
    fld qword ptr [eax+8]
    fmulp st(1),st(0)
    fnstsw word ptr [edx+12]
    fld qword ptr [eax]
    fsubrp st(1),st(0)
    finish qword
.macro integer w,type
begin int\w
    load qword
    fistp \type ptr [edx]
    endprobe
begin from\w
    fild \type ptr [eax]
    extended
.endm
integer 16,word
integer 32,dword
integer 64,qword
begin trunc87
    load qword
    fisttp qword ptr [edx]
    endprobe
begin istore87
    fistp qword ptr [edx]
    endprobe
chain bench_add,fadd
chain bench_sub,fsub
chain bench_mul,fmul
.macro stores name,op,type
begin \name
    fld qword ptr [eax]
    .rept 32
        \op \type ptr [edx]
    .endr
    fstp st(0)
    endprobe
.endm
stores bench_float,fst,dword
stores bench_int,fist,dword
.section .note.GNU-stack,"",@progbits
.text
.macro paired op
begin pair_\op
    \op st(1),st(0)
    extended
.endm
paired faddp
paired fsubp
paired fmulp
paired fdivp
begin memint
    load qword
    fiadd dword ptr [eax+8]
    fisub word ptr [eax+8]
    fnstsw word ptr [edx+10]
    fimul dword ptr [eax+8]
    fidiv word ptr [eax+8]
    fnstsw word ptr [edx+12]
    fisubr word ptr [eax+8]
    fidivr dword ptr [eax+8]
    finish qword
.section .note.GNU-stack,"",@progbits
