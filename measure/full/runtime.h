#pragma once
#include "cpu.h"
// Guest scalar memory may be unaligned and externally changed between
// instructions. Preserve polling reads at -O2. LOCK uses separate atomics.
#define GUEST_SCALAR(type, name) typedef type name __attribute__((aligned(1),may_alias))
GUEST_SCALAR(uint16_t, guest16);
GUEST_SCALAR(uint32_t, guest32);
GUEST_SCALAR(uint64_t, guest64);
GUEST_SCALAR(float, guestf32);
GUEST_SCALAR(double, guestf64);
#define GUEST_AT(type,a) (*(volatile type *)((uintptr_t)g_mem+(uint32_t)(a)))
#undef MR8
#undef MR16
#undef MR32
#undef MR64
#undef MRF32
#undef MRF64
#define MR8(a) GUEST_AT(uint8_t,a)
#define MR16(a) GUEST_AT(guest16,a)
#define MR32(a) GUEST_AT(guest32,a)
#define MR64(a) GUEST_AT(guest64,a)
#define MRF32(a) GUEST_AT(guestf32,a)
#define MRF64(a) GUEST_AT(guestf64,a)
typedef unsigned U;
typedef struct Scope Scope;
// No pointer into guest memory or a host activation survives a deferred C1.
typedef struct {
    uint64_t a,b,q;
    U kind;
} PendingC1;
typedef struct {
    CPU cpu;
    int x87_exp[8];
    PendingC1 rounding;
    U x87_busy;
    U source;
    Scope *chain,*destination;
    U reason,value,cleaned,mxcsr_delta;
} Thread;
typedef int (*Entry)(Thread*);
enum { NEXT, RETURNED, UNWIND };
enum { HOLE=1, UNSUPPORTED, WRONG_RETURN, BAD_UNWIND, TEST_FAILURE, GUEST_BREAKPOINT, BAD_MXCSR, X87_PENDING };
extern U first,count;
extern Entry regions[];
_Noreturn void fault(U source,U target,U why);
int tail(Thread*,U,U);
int popret(Thread*,U,U);
int invoke(Thread*,U,U,U);
void query_cpu(Thread*,U);
void store_mxcsr(Thread*,U);
void load_mxcsr(Thread*,U,U);
void wait_x87(Thread*,U);

#include "x87.h"

#if defined(PE_COUNT)
void pe_x87(U pc,U fast);
#define PE_X87(pc,fast) pe_x87(pc,fast)
#else
#define PE_X87(pc,fast) ((void)0)
#endif
