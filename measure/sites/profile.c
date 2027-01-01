// One local host profile, used identically on i686 and Wasm. Only single-
// subleaf queries used by this image. Never synthesize unknown CPU features.
#include <cpuid.h>
#include <stdio.h>
static void capture(unsigned first,unsigned last){
    for(unsigned leaf=first;leaf<=last;leaf++){
        unsigned a,b,c,d;
        __cpuid_count(leaf,0,a,b,c,d);
        printf("{%uu,%uu,%uu,%uu,%uu},\n",leaf,a,b,c,d);
    }
}
int main(void){
    capture(0,2);
    if(__get_cpuid_max(0,0)>=6)capture(6,6);
    capture(0x80000000u,__get_cpuid_max(0x80000000u,0));
}
