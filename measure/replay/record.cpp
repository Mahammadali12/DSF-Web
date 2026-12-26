// Command boundaries follow bridge.h. Prefix repeated geometry with a dictionary ID
// while preserving every upload. An ID of zero means the entire packet follows.
#include "bridge.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <unordered_map>
static FILE *out;
static unsigned frame=1, count, uploads;
static unsigned long long bytes;
static std::unordered_map<std::string,unsigned> blocks;
static void put(const void *p,size_t n){
    if(n && fwrite(p,1,n,out)!=n)abort();
}
void record(Header h,const unsigned char *data){
    static unsigned start=atoi(getenv("TRACE_FIRST")),end=atoi(getenv("TRACE_LAST"));
    if(frame>end)return;
    if(frame<start && (h.op==FLIP||h.op==DRAW||h.op==CLEAR)){
        if(h.op==FLIP){frame=h.id+1;if(frame==start && out){if(fclose(out))abort();out=nullptr;uploads=bytes=0;}}
        return;
    }
    if(!out){
        char name[80]; snprintf(name,sizeof name,"trace/%u.bin",frame<start?0:frame);
        out=fopen(name,"wb"); if(!out)abort();
    }
    put(&h,sizeof h);
    unsigned id=0, sent=h.bytes;
    if(h.op==DRAW){
        Pipeline p; memcpy(&p,data,sizeof p);
        unsigned cut=sizeof p+16*(p.vc+p.pc)+sizeof(Batch);
        if(cut>h.bytes)abort();
        if(h.bytes-cut>512){
            auto [it,fresh]=blocks.try_emplace(std::string((const char*)data+cut,h.bytes-cut),blocks.size()+1);
            id=it->second;
            if(!fresh)sent=cut;
        }
        count++;
    }
    if(h.op==UPLOAD||h.op==UPLOAD_DDS)uploads++;
    put(&id,4);put(&sent,4);put(data,sent);
    bytes+=h.bytes;
    if(h.op==FLIP){
        if(h.id!=frame)abort();
        fprintf(stderr,"[trace] %u %u %u %llu %ld %zu\n",frame,count,uploads,bytes,ftell(out),blocks.size());
        if(fclose(out))abort();
        frame++;count=uploads=bytes=0;out=nullptr;
    }
}
