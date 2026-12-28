#pragma once
#include "bench.h"
BENCH void PlatformOpen(int,int,const char*);
BENCH void PlatformSwap(void);
BENCH void PlatformClose(void);
void *ArenaAlloc(unsigned);
void *ArenaZero(unsigned,unsigned);
void ArenaFree(void*);
#define RL_MALLOC ArenaAlloc
#define RL_CALLOC ArenaZero
#define RL_FREE ArenaFree
