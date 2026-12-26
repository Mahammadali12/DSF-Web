#include "test.h"
static char output[4000000];
char *cursor=output;
double epoch;
guest_fn_t g_dtab[DISPATCH_TEXT_SIZE];
void dispatch_indirect(CPU *c,U pc){
    fprintf(stderr,"missing indirect target %08x at %08x\n",pc,c->eip);
    abort();
}
int main(void){
    CHECK(!emscripten_is_main_browser_thread());
    epoch=emscripten_get_now();
    g_dtab[PC_vector-DISPATCH_TEXT_BASE]=FN_vector;
    CHECK(dispatch_fast(PC_vector)==FN_vector && !dispatch_fast(0));
    LOG("start %d %d %d\n",emscripten_has_threading_support(),emscripten_is_main_browser_thread(),CALLS);
    MAIN_THREAD_EM_ASM({globalThis.beginTest();});
    stress();
    frames();
    CHECK(cursor<output+sizeof(output));
    MAIN_THREAD_EM_ASM({globalThis.finishTest(UTF8ToString($0));},output);
    return 0;
}
