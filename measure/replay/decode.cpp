#include "bridge.h"
#include <vector>
#include <cstring>
#include <cstdint>
#include <cstdio>
#include <emscripten.h>
using Bytes=std::vector<unsigned char>;
extern void dispatch(Header,unsigned char*);
#ifdef LIVE_REPLAY
extern void replay_dispatch(Header,unsigned char*,const unsigned char*);
#endif
static std::vector<Bytes> dictionary(1);
static Bytes data;
static unsigned last;
extern "C" EMSCRIPTEN_KEEPALIVE int replay(unsigned char* p,unsigned n,unsigned frame){
    if(last && frame!=last+1)return -1;
    unsigned flips=0;
    while(n){
        Header h; unsigned id,len;
        if(n<20 || flips)return -2;
        memcpy(&h,p,12);memcpy(&id,p+12,4);memcpy(&len,p+16,4);
        p+=20;n-=20;
        if(len>n||h.bytes<len||h.bytes>(256u<<20)||id>dictionary.size())return -3;
#ifdef LIVE_REPLAY
        const unsigned char *geometry=nullptr;
        if(data.size()<h.bytes)data.resize(h.bytes);
#else
        data.resize(h.bytes);
#endif
        if(len)memcpy(data.data(),p,len);
        if(id==dictionary.size()){
            if(len!=h.bytes||len<sizeof(Pipeline))return -4;
            Pipeline s;memcpy(&s,p,sizeof s);
            unsigned cut=sizeof s+16*(s.vc+s.pc)+sizeof(Batch);
            if(cut>len)return -5;
            dictionary.emplace_back(p+cut,p+len);
#ifdef LIVE_REPLAY
            geometry=dictionary.back().data();
#endif
        }else if(h.bytes!=len){
            if(!id||dictionary[id].size()!=h.bytes-len)return -6;
#ifdef LIVE_REPLAY
            geometry=dictionary[id].data();
#else
            memcpy(data.data()+len,dictionary[id].data(),h.bytes-len);
#endif
        }
        if(h.op==FLIP){++flips;if(h.id!=frame)return -7;}
#ifdef LIVE_REPLAY
        replay_dispatch(h,data.data(),geometry);
#else
        dispatch(h,data.data());
#endif
        p+=len;n-=len;
    }
    last=frame;
    return flips==unsigned(frame!=0)?0:-8;
}
