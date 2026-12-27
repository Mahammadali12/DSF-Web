#include "bench.h"
int main(void);
__declspec(dllimport) __declspec(noreturn) void __stdcall ExitProcess(U);
void entry(void){
    int status=main();  // includes CloseWindow
    ExitProcess(BenchFinish(status));
}
