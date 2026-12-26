#pragma once
#include "cpu.h"
typedef unsigned U;
typedef struct Scope Scope;
typedef struct {
    CPU cpu;
    U source;
    Scope *chain,*destination;
    U reason,value,cleaned;
} Thread;
typedef int (*Entry)(Thread*);
enum { NEXT, RETURNED, UNWIND };
enum { HOLE=1, UNSUPPORTED, WRONG_RETURN, BAD_UNWIND, TEST_FAILURE };
extern U first,count;
extern Entry regions[];
_Noreturn void fault(U source,U target,U why);
int tail(Thread*,U,U);
int popret(Thread*,U,U);
int invoke(Thread*,U,U,U);
