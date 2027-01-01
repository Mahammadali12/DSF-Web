// Appended only for the extended regression test.
.text
begin recompute
    fld qword ptr [eax]
    fsqrt
    fnstsw word ptr [edx+8]
    fnclex
    fnstsw word ptr [edx+10]
    fdiv qword ptr [eax+8]
    fnstsw word ptr [edx+12]
    fnclex
    fsqrt
    finish qword
begin multiple
    fld qword ptr [eax]
    fsqrt
    fdiv qword ptr [eax+8]
    fdivr qword ptr [eax+8]
    finish qword
begin discard
    fld qword ptr [eax]
    fsqrt
    fabs
    finish qword
begin clear_pending
    fld qword ptr [eax]
    fsqrt
    fnclex
    fnstsw word ptr [edx+8]
    fdiv qword ptr [eax+8]
    finish qword
begin env
    fld qword ptr [eax]
    fsqrt
    fnstenv [edx+32]
    mov ax,word ptr [edx+36]
    mov word ptr [edx+8],ax
    fnstsw ax
    mov word ptr [edx+10],ax
    finish qword
begin save
    fld qword ptr [eax]
    fdiv qword ptr [eax+8]
    fsave [edx+32]
    mov ax,word ptr [edx+36]
    mov word ptr [edx+8],ax
    fnstcw word ptr [edx+10]
    endprobe
begin initialize
    fld qword ptr [eax]
    fsqrt
    finit
    fnstcw word ptr [edx+8]
    endprobe
begin hold
    fld qword ptr [eax]
    fsqrt
    ret
begin observe
    fnstsw ax
    mov word ptr [edx+8],ax
    finish qword
.section .note.GNU-stack,"",@progbits

.text
.macro cmpflags
    setb byte ptr [edx]
    sete byte ptr [edx+1]
    setp byte ptr [edx+2]
    seto byte ptr [edx+3]
    sets byte ptr [edx+4]
    fstp st(0)
    endprobe
.endm
begin compare_int
    fild qword ptr [eax+8]
    fild qword ptr [eax]
    fcomip st,st(1)
    cmpflags
begin compare_zero
    fld qword ptr [eax]
    fdiv qword ptr [eax+8]
    fst dword ptr [edx+12]
    fldz
    fxch st(1)
    fcomip st,st(1)
    cmpflags
begin compare_quiet
    fld qword ptr [eax+8]
    fld qword ptr [eax]
    fucomip st,st(1)
    cmpflags
.section .note.GNU-stack,"",@progbits

.text
begin negate_product
    fild qword ptr [eax]
    fld qword ptr [eax+8]
    fmulp st(1),st
    fchs
    fnstsw word ptr [edx+8]
    fst dword ptr [edx+10]
    finish qword
.section .note.GNU-stack,"",@progbits

.text
begin absolute_quotient
    fild qword ptr [eax]
    fdivr qword ptr [eax+8]
    fabs
    fnstsw word ptr [edx+8]
    fst dword ptr [edx+10]
    finish qword
.section .note.GNU-stack,"",@progbits

.text
begin filter_cutoff
    fld dword ptr [eax]
    fmul dword ptr [eax+4]
    fild dword ptr [eax+8]
    fdivp st(1),st
    fptan
    fstp st(0)
    fld1
    fdivrp st(1),st
    fstp dword ptr [edx]
    endprobe
.section .note.GNU-stack,"",@progbits

.text
.macro exp87
    fldl2e
    fmulp st(1),st
    fld st(0)
    frndint
    fxch st(1)
    fsub st(0),st(1)
    f2xm1
    fld1
    faddp st(1),st
    fscale
    fstp st(1)
.endm
begin audio_curve
    mov dword ptr [edx+32],0x3fb8aa3b
    mov dword ptr [edx+36],0x40c90fdb
    mov dword ptr [edx+40],0xbf000000
    mov dword ptr [edx+44],0x3f7fcb92
    mov dword ptr [edx+48],0xbcbc6a7f
    mov dword ptr [edx+52],0xbe28c155
    mov dword ptr [edx+56],0x407d1340
    mov dword ptr [edx+60],0x3f333333
    mov dword ptr [edx+64],0x3f000000
    fld dword ptr [eax]
    fld st(0)
    fsqrt
    fxch st(1)
    fdiv dword ptr [eax+4]
    fld st(0)
    fldln2
    fxch st(1)
    fyl2x
    fmul dword ptr [edx+32]
    fxch st(1)
    fmul dword ptr [edx+36]
    fild dword ptr [eax+8]
    fdivp st(1),st
    fmul dword ptr [edx+40]
    exp87
    fst dword ptr [edx]
    fld dword ptr [edx+44]
    fcomip st,st(1)
    fstp st(0)
    mov ecx,dword ptr [edx]
    cmovbe ecx,dword ptr [edx+44]
    mov dword ptr [edx+68],ecx
    fld st(0)
    fmul st(0),st(1)
    fmul dword ptr [edx+48]
    fxch st(1)
    fmul dword ptr [edx+52]
    faddp st(1),st
    fadd dword ptr [edx+56]
    exp87
    fadd dword ptr [edx+60]
    fld dword ptr [edx+68]
    fmul st(0),st(0)
    fld1
    fsubrp st(1),st
    fmul dword ptr [edx+64]
    fmulp st(1),st
    fmulp st(1),st
    fstp dword ptr [edx+4]
    endprobe
.section .note.GNU-stack,"",@progbits

.text
begin audio_trig
    fild dword ptr [eax+8]
    fld1
    fdivrp st(1),st
    fmul dword ptr [eax]
    fmul dword ptr [eax+4]
    fld st(0)
    fcos
    mov dword ptr [edx+32],0x3f7fcb92
    fmul dword ptr [edx+32]
    fadd st(0),st
    fstp dword ptr [edx]
    fsin
    fstp dword ptr [edx+4]
    endprobe
.section .note.GNU-stack,"",@progbits

.text
begin examine
    fld qword ptr [eax]
    fxam
    fnstsw word ptr [edx+8]
    fdiv qword ptr [eax+8]
    fxam
    fnstsw word ptr [edx+10]
    fstp qword ptr [edx]
    fxam
    fnstsw word ptr [edx+12]
    endprobe
.section .note.GNU-stack,"",@progbits

.text
.macro remainder87 name,op
begin \name
    fld qword ptr [eax+8]
    fild qword ptr [eax]
    \op
    fnstsw word ptr [edx+8]
    fstp st(1)
    finish qword
.endm
remainder87 reduce_trunc,fprem
remainder87 reduce_nearest,fprem1
.section .note.GNU-stack,"",@progbits
