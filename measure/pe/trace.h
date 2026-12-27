#pragma once
#include "runtime.h"
#include "image.h"
typedef struct {Thread t; unsigned char seen[PE_LENGTH];} Guest;
#define TRACE_ENTRY(t,pc) (((Guest*)(t))->seen[(pc)-PE_CODE]=1)
