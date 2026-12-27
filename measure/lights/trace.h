#pragma once
extern unsigned relaxed;
#define TRACE_RELAXED(t,pc) (++relaxed)
