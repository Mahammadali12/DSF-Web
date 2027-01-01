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
