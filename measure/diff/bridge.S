// Save the incoming context below the largest admitted guest frame.
// The original and the lift both use the caller's real ESP. The reference
// RET returns to a per-entry observer, with its own immediate cleanup.
.text
.macro HOOK id,adj,next
.globl hook\id
hook\id:
    lea -3072(%esp),%esp
    pushfl
    pushal
    mov %esp,%ebp
    lea 63(%ebp),%eax
    and $-16,%eax
    fxsave (%eax)
    fninit
    cld
    and $-16,%esp
    sub $8,%esp
    push $\id
    push %ebp
    call prepare
    mov %ebp,%esp
    movl $post\id,3108(%ebp)
    lea 63(%ebp),%eax
    and $-16,%eax
    fxrstor (%eax)
    popal
    popfl
    lea 3072(%esp),%esp
    jmp original\id
post\id:
    lea -(516+\adj)(%esp),%esp
    pushfl
    pushal
    mov %esp,%ebp
    lea -512(%ebp),%eax
    and $-16,%eax
    fxsave (%eax)
    fninit
    cld
    lea -2560(%ebp),%esp
    and $-16,%esp
    sub $8,%esp
    push $\id
    push %ebp
    call compare
    mov %ebp,%esp
    lea -512(%ebp),%eax
    and $-16,%eax
    fxrstor (%eax)
    popal
    popfl
    lea 512(%esp),%esp
    ret $\adj
original\id:
.endm
