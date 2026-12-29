/* DGL2 uses bounded four-way slots. The hash selects a candidate only.
 * Verify every byte, including indices and the base vertex, before omitting
 * geometry. Dynamic buffer writes can otherwise display stale vertices. */
static int same_block(const u8 *a,const u8 *b,u32 n){
    while(n>=16){
        u32 x[4],y[4];
        __builtin_memcpy(x,a,16);__builtin_memcpy(y,b,16);
        if((x[0]^y[0])|(x[1]^y[1])|(x[2]^y[2])|(x[3]^y[3]))return 0;
        a+=16;b+=16;n-=16;
    }
    while(n--)if(*a++!=*b++)return 0;
    return 1;
}
static u32 geometry_slot(const Pipeline *s,const Batch *b,const u8 *v,
                         const u8 **blocks,u32 min,const u8 *idx,u32 size){
    enum { SLOTS=32768, LIMIT=80<<20 };
    static struct Entry {u32 key,length,offset,generation,used;} table[SLOTS];
    static u32 generation,head,clock;
    static u8 *memory;
    if(size<257||size>(512u<<10))return 0;
    if(!memory){
        memory=sys_mmap(0,LIMIT,PROT_R|PROT_W,MAP_PRIV|MAP_ANON,-1,0);
        if((u32)memory>=0xfffff001u){memory=0;return 0;}
    }
    u32 key=((u32)v*0x9e3779b1u)^((u32)idx*0x85ebca6bu)^(size*0xc2b2ae35u);
    key^=key>>16;
    u32 id=key&(SLOTS-4);
    ++clock;
    const u8 *parts[18]={v};
    u32 sizes[18]={b->stride*b->verts},count=1;
    for(u32 i=0;i<15;i++)if(s->extraStride[i]){
        parts[count]=blocks[i];sizes[count++]=s->extraStride[i]*b->verts;
    }
    parts[count]=(const u8*)&min;sizes[count++]=4;
    if(b->indices){parts[count]=idx;sizes[count++]=b->indices*b->element;}
    for(u32 way=key&(SLOTS-4);way<(key&(SLOTS-4))+4;way++){
        struct Entry *e=&table[way];
        if(e->used<table[id].used)id=way;
        if(e->key!=key||e->length!=size)continue;
        if(e->generation!=generation && !(e->generation+1==generation && e->offset>=head))continue;
        u32 off=e->offset,i=0;
        for(;i<count;i++){
            if(!same_block(memory+off,parts[i],sizes[i]))break;
            off+=sizes[i];
        }
        if(i==count){e->used=clock;return way+1;}
    }
    if(head+size>LIMIT){generation++;head=0;}
    u8 *dst=memory+head;
    table[id]=(struct Entry){key,size,head,generation,clock};
    head+=size;
    for(u32 i=0;i<count;i++){
        const u8 *src=parts[i];u32 n=sizes[i];
        __asm__ volatile("rep movsb":"+D"(dst),"+S"(src),"+c"(n)::"memory");
    }
    return (id+1)|0x80000000u;
}
