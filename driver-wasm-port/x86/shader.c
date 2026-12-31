// Specialized translation of Driver's shader binding lookup, 0xbc6ef0..0xbc6f94.
// The PE digest and dispatch slot are checked by shader-link.py and the worker.
// Only entire iterations retire here. A partial iteration, hash collision or
// unproved address goes through the normal per-instruction translation.
#include <stdint.h>
#include <wasm_simd128.h>

typedef uint32_t U;
typedef struct {
    U eax, edx, ebx, esi, edi, status, blocks, changed;
    v128_t x0;
} Result;
_Static_assert(__builtin_offsetof(Result,x0)==32,"unexpected SIMD alignment");

static inline int span(U p,U bytes,U mode) {
    if(p>0x40000000u-bytes)return 0;
    const uint8_t *pages=(const uint8_t *)1124073472u;
    return (pages[p>>12]&pages[(p+bytes-1)>>12]&mode)==mode;
}
static inline int overlap(U p,U n,U other,U bytes) {
    return p<other+bytes && other<p+n;
}
static inline U word(U p) {
    U x;
    __builtin_memcpy(&x,(const void *)p,4);
    return x;
}
static inline void store(U p,U v) {
    __builtin_memcpy((void *)p,&v,4);
}
static inline U compare(U a,U b) {
    U v=a-b;
    return (a<b) | ((__builtin_parity(v&255)^1)<<2) | ((a^b^v)&16) |
        ((v==0)<<6) | ((v>>24)&128) | (((a^b)&(a^v))>>20&2048);
}

__attribute__((export_name("shaderLookup")))
U shader_lookup(Result *out,U fuel,U sp,U bp,U obj,U desc,U i,U limit) {
    const U stack=sp+16;
    if(fuel<2 || !span(stack,16,3))return 0;
    U used=0, eax=0, edx=0, changed=0;
    do {
        if(fuel-used<2 || !span(desc+12,4,1))break;
        U meta=word(desc+12)+8*i;
        if(!span(meta,8,1))break;
        U key=word(meta+4), slot=obj+0x1d0d0+4*(key&255);
        // The original stores the metadata pointer before the table read.
        if(!span(slot,4,1)||overlap(slot,4,stack+4,4))break;
        U binding=word(slot);
        if(!binding){
            store(stack+4,meta);
            eax=0;edx=key;
            used+=2;
        }else{
            // The hit block at 0xbc6f1f falls through the increment and
            // comparison. Its branch retires the third block, not a fourth.
            if(fuel-used<3 || !span(binding,8,1) ||
               overlap(binding,8,stack+4,4) || word(binding)!=key)break;
            if(!span(desc+8,4,1)||overlap(desc+8,4,stack+4,4)||!span(bp+8,4,1))break;
            U src=word(desc+8)+word(stack);
            U layout=word(binding+4);
            U base=obj+0x1824c+4*(layout&65535);
            if(!span(src,16,1)||!span(base,4,1)||overlap(base,4,stack+4,4))break;
            U data=word(base), offset=(layout>>24)*32;
            U a=data+((layout>>16)&255)*32,b=data+offset;
            if(!span(a,20,2)||!span(b,20,2)||
               overlap(a,20,stack,16)||overlap(b,20,stack,16)||
               overlap(a,20,base,4)||overlap(b,20,base,4))break;

            // Retain x86 store order. An output can alias the metadata
            // or a source, so reread the metadata after each vector store.
            store(stack+4,meta);
            v128_t vector=wasm_v128_load((const void *)src);
            wasm_v128_store((void *)a,vector);
            store(a+16,word(meta));
            limit=word(stack+12);
            desc=word(bp+8);
            wasm_v128_store((void *)b,vector);
            store(b+16,word(meta));
            i=word(stack+8);
            eax=offset;edx=data;
            out->x0=vector;changed=1;
            used+=3;
        }
        store(stack,word(stack)+16);
        store(stack+8,++i);
    }while(i<limit);
    if(!used)return 0;
    out->eax=eax;out->edx=edx;out->ebx=limit;out->esi=i;out->edi=desc;
    out->status=compare(i,limit);out->blocks=used;out->changed=changed;
    return i<limit?0xbc6ef0:0xbc6f95;
}

// 0xbc6ff0 reads four vectors and writes two destinations per vector.
// Keep all scratch stores because the next block can observe the stack.
typedef struct {
    U eax, edx, ebx, esi, edi, ebp, status, blocks;
} Upload;

static inline U octet(U p) { return *(const uint8_t *)p; }
static inline int writable(U p,U stack,U vectors,U tags) {
    return span(p,20,2) && !overlap(p,20,stack,48)
        && !overlap(p,20,vectors,64) && !overlap(p,20,tags,28);
}

__attribute__((export_name("shaderUpload")))
U shader_upload(Upload *out,U fuel,U sp,U obj,U eax,U edx,U ebx,U edi) {
    const U stack=sp+16,table=obj+0x1824c;
    if(!span(stack,48,3)||!span(table,1024,1)||overlap(stack,48,table,1024))return 0;
    U used=0,left=word(stack+16),last=0,lastWord=0;
    do {
        const U v=eax-32,tags=edi-16;
        if(!span(v,64,1)||!span(tags,28,1)||!span(ebx-2,3,1)||!span(edx-2,19,1)||
           overlap(stack,48,v,64)||overlap(stack,48,tags,28)||
           overlap(stack,48,ebx-2,3)||overlap(stack,48,edx-2,19))break;
        U base[4],indices[8],dst[8];
        // Validate the complete iteration before performing any store.
        #pragma clang loop unroll(full)
        for(U j=0;j<4;j++){
            U p=j?edx+(j-1)*8:ebx;
            base[j]=word(table+4*octet(p-2));
            indices[j*2]=octet(p-1);
            indices[j*2+1]=octet(p);
            dst[j*2]=base[j]+32*indices[j*2];
            dst[j*2+1]=base[j]+32*indices[j*2+1];
            if(!writable(dst[j*2],stack,v,tags)||!writable(dst[j*2+1],stack,v,tags))goto done;
        }
        for(U j=0;j<4;j++)store(stack+4*j,base[j]);
        for(U j=1;j<8;j++)store(stack+16+4*j,indices[j]);
        #pragma clang loop unroll(full)
        for(U j=0;j<4;j++){
            v128_t data=wasm_v128_load((const void *)(v+16*j));
            U tag=word(tags+8*j);
            wasm_v128_store((void *)dst[j*2],data);
            store(dst[j*2]+16,tag);
            store(dst[j*2+1]+16,tag);
            wasm_v128_store((void *)dst[j*2+1],data);
        }
        last=dst[7];lastWord=word(v+60);
        eax+=64;edx+=32;ebx+=32;edi+=32;
        store(stack+16,--left);
        used++;
    }while(used<fuel && left);
done:
    if(!used)return 0;
    out->eax=eax;out->edx=edx;out->ebx=ebx;out->esi=last;out->edi=edi;out->ebp=lastWord;
    out->status=compare(left+1,1);out->blocks=used;
    return left?0xbc6ff0:0xbc71c5;
}

// Fuse 0x40a480, its call to 0x4085d0 and the 0x40a4cc return path.
// The caller supplies a fixed mask and a zero vector. Preserve its entire
// stack image, including the arguments and register spills of the callee.
__attribute__((export_name("clearFourth")))
U clear_fourth(U sp,U vec,U esi,U edi,U ebp,U ebx) {
    const U scratch=sp-104;
    if(!span(scratch,108,3)||!span(vec,16,3)||overlap(vec,16,scratch,108))return 0;
    v128_t zero=wasm_i32x4_splat(0);
    v128_t data=wasm_i32x4_replace_lane(wasm_v128_load((const void *)vec),3,0);
    store(sp-52,esi);
    wasm_v128_store((void *)(sp-48),zero);
    wasm_v128_store((void *)(sp-32),wasm_i32x4_make(0,0,0,-1));
    store(sp-56,sp-48);
    store(sp-60,vec);
    store(sp-64,sp-32);
    store(sp-68,sp-16);
    store(sp-72,0x40a4cc);
    // The selector saves its registers below its own 16-byte local frame.
    store(sp-104,edi);
    store(sp-100,vec);
    store(sp-96,ebp);
    store(sp-92,ebx);
    wasm_v128_store((void *)(sp-88),zero);
    wasm_v128_store((void *)(sp-16),data);
    wasm_v128_store((void *)vec,data);
    return 1;
}
