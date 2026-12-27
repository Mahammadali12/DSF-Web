#pragma once
float acosf(float),asinf(float),atan2f(float,float),cosf(float),fabsf(float),floorf(float),
      fmaxf(float,float),fminf(float,float),sinf(float),sqrtf(float);
double floor(double),tan(double);
#define sqrtf __builtin_sqrtf
#define sqrt __builtin_sqrt
#define ceil __builtin_ceil
#define floor __builtin_floor
#define trunc __builtin_trunc
#define nearbyint __builtin_nearbyint
