#include "bridge.h"
#include <cstddef>
#include <cstdio>
int main(){
    printf(R"({"draw":%d,"pipeline":%zu,"batch":%zu,"vc":%zu,"pc":%zu,"extra":%zu,"stride":%zu,"verts":%zu,"indices":%zu,"element":%zu})",
        DRAW,sizeof(Pipeline),sizeof(Batch),offsetof(Pipeline,vc),offsetof(Pipeline,pc),
        offsetof(Pipeline,extraStride),offsetof(Batch,stride),offsetof(Batch,verts),
        offsetof(Batch,indices),offsetof(Batch,element));
}
