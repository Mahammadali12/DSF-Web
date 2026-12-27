#pragma once
typedef unsigned U;
typedef void (*FrameFn)(U);
#if defined(_WIN32) && !defined(HOST)
#define BENCH __declspec(dllimport)
#elif defined(_WIN32)
#define BENCH __declspec(dllexport)
#else
#define BENCH
#endif
BENCH int BenchConfig(int);
BENCH void BenchLoop(FrameFn);
BENCH void BenchInspect(U,void*,U,U,U,U);
BENCH int BenchFinish(int);
