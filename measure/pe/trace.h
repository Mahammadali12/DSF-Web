#pragma once
#include "runtime.h"
#include "image.h"
typedef struct {Thread t; unsigned char seen[PE_LENGTH];} Guest;
#define TRACE_ENTRY(t,pc) (((Guest*)(t))->seen[(pc)-PE_CODE]=1)
#ifdef PROFILE
// Only in a separate Wasm build, on fused body entry, once per step.
#ifdef __wasm__
__attribute__((import_module("env"),import_name("mark")))
#endif
void mark(U);
#undef TRACE_ENTRY
#define TRACE_ENTRY(t,pc) do { ((Guest*)(t))->seen[(pc)-PE_CODE]=1; \
    if((pc)==PE_INTEGRATE || (pc)==PE_RASTER)mark((pc)==PE_INTEGRATE); }while(0)
#endif
