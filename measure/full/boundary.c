// Exercise a generated caller through the normal nested invoke. Substitute
// just the callee's region in this test instance, leaving image objects intact.
#include "runtime.h"
#include "boundary.h"
static U want_unwind, initial, observed;
static U stack[64];
static int callee(Thread *t){
    CPU *c=&t->cpu;
    if(c->eip!=DESTINATION || c->esp!=initial-8 || MR32(c->esp)!=RESUME ||
       MR32(c->esp+4)!=ARGUMENT || c->ecx!=17 || !c->cf || c->zf)
        fault(t->source,c->eip,TEST_FAILURE);
    observed++;
    c->eax=44;c->ecx=33;c->edi=99;c->cf=0;c->zf=1;c->of=1;
    if(want_unwind){
        c->esp=initial-16;c->eip=DESTINATION;
        return UNWIND;
    }
    return popret(t,DESTINATION,4);
}
int boundary(void){
    U page=(DESTINATION-first)>>8;
    Entry saved=regions[page];
    regions[page]=callee;
    observed=0;
    for(want_unwind=0;want_unwind<2;want_unwind++){
        Thread t={0};
        CPU *c=&t.cpu;
        initial=(U)(stack+32);
        c->esp=initial;c->eip=CALL_SITE;c->ecx=17;c->cf=1;
        MR32(initial)=RESUME;
        int rc=regions[(CALL_SITE-first)>>8](&t);
        if(observed!=want_unwind+1 || c->eax!=44 || c->ecx!=33 || c->edi!=99 ||
           c->cf || !c->zf || !c->of ||
           (want_unwind ? (rc!=UNWIND || c->esp!=initial-16 || c->eip!=DESTINATION)
                        : (rc!=RETURNED || c->esp!=initial+4 || c->eip!=RESUME)))
            fault(CALL_SITE,c->eip,TEST_FAILURE);
    }
    regions[page]=saved;
    // Overlap by three words. Each load after the first must see the
    // preceding store, even with misalignment and different base registers.
    static U buffer[600];
    for(U skew=0;skew<4;skew++){
        Thread t={0};
        U dest=(U)buffer+MEMBER+skew;
        t.cpu.ecx=(U)buffer+skew;
        t.cpu.esp=initial;
        MR32(initial)=dest-4;
        for(U i=0;i<5;i++)MR32(dest-4+i*4)=100+i;
        if(invoke(&t,COPY_SITE,COPY_SITE,RESUME) || t.cpu.esp!=initial+4)
            fault(COPY_SITE,t.cpu.eip,TEST_FAILURE);
        for(U i=0;i<5;i++)if(MR32(dest-4+i*4)!=100)
            fault(COPY_SITE,dest,TEST_FAILURE);
        observed++;
    }
    return observed;
}
#ifndef __wasm__
int __wrap_main(void){return boundary()!=6;}
#endif
