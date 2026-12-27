// i386 regparm(2): EAX points to raw operand bits, EDX to the trace.
// No FP operands pass through a compiler or a C calling convention.
.intel_syntax noprefix
.text
.macro begin name
.globl \name
.type \name,@function
\name:
.endm
.macro endprobe
    fnstsw word ptr [edx+16]
    ret
.endm
begin reset87
    fninit
    fldcw word ptr [eax]
    fnclex
    fnstcw word ptr [edx+8]
    endprobe
begin clear87
    fnclex
    endprobe
.macro load width
    fld \width ptr [eax]
    fnstsw word ptr [edx+8]
.endm
.macro finish width
    fnstsw word ptr [edx+14]
    fstp \width ptr [edx]
    endprobe
.endm
.macro probes w, width
begin load\w
    load \width
    finish \width
begin sqrt\w
    load \width
    fsqrt
    finish \width
begin div\w
    load \width
    fdiv \width ptr [eax+8]
    finish \width
begin reverse\w
    load \width
    fdivr \width ptr [eax+8]
    finish \width
begin reciprocal\w
    load \width
    fsqrt
    fnstsw word ptr [edx+10]
    fld1
    fnstsw word ptr [edx+12]
    fdivrp st(1),st(0)
    finish \width
begin popdiv\w
    load \width
    fld \width ptr [eax+8]
    fnstsw word ptr [edx+10]
    fdivp st(1),st(0)
    finish \width
begin revreg\w
    load \width
    fld \width ptr [eax+8]
    fnstsw word ptr [edx+10]
    fdivr st(0),st(1)
    fnstsw word ptr [edx+12]
    fstp st(1)
    finish \width
.endm
probes 32,dword
probes 64,qword
// Keep the quotient in an x87 register until it is back in range.
begin wide_sqrt
    load qword
    fdiv qword ptr [eax+8]
    fnstsw word ptr [edx+10]
    fsqrt
    finish qword
begin wide_double_div
    load qword
    fdiv qword ptr [eax+8]
    fnstsw word ptr [edx+10]
    fdiv qword ptr [eax+8]
    finish qword
begin wide_ratio
    load qword
    fdiv qword ptr [eax+8]
    fnstsw word ptr [edx+10]
    fld st(0)
    fnstsw word ptr [edx+12]
    fdivp st(1),st(0)
    finish qword
begin narrow
    load qword
    finish dword
// Amortize timing overhead with a dependent arithmetic chain.
.macro chain name,op,fast=0
begin \name
    fld qword ptr [eax]
    .rept 32
    .ifc \op,fsqrt
        fsqrt
    .else
        \op qword ptr [eax+8]
    .endif
    .endr
    .if \fast
        fstp qword ptr [edx]
        ret
    .else
        finish qword
    .endif
.endm
chain chain_root,fsqrt
chain chain_div,fdiv
chain chain_rev,fdivr
// Keep status observation out of the fused bodies. Capture it on return.
begin status_after
    endprobe
begin fast_mix
    fld1
    fld qword ptr [eax]
    fsqrt
    fxch st(1)
    fdiv st(0),st(1)
    fstp st(1)
    fstp qword ptr [edx]
    ret
chain fast_root,fsqrt,1
chain fast_div,fdiv,1
chain fast_rev,fdivr,1
.section .note.GNU-stack,"",@progbits
