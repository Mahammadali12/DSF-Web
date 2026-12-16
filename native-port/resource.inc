/* Resource-owned CPU backing. Keep each mip alive across UnlockRect. */
typedef struct { u8 *data; u32 bytes; } Mapping;
static u8 *resource_map(Mapping *m,u32 bytes){
    if(!bytes || bytes>0x20000000)return 0;
    if(!m->data){
        u8 *p=sys_mmap(0,bytes,PROT_R|PROT_W,MAP_PRIV|MAP_ANON,-1,0);
        if((u32)p>=0xfffff001u)return 0;
        m->bytes=bytes;
        m->data=p;
    }
    return m->bytes>=bytes?m->data:0;
}
static void resource_free(Mapping *m){
    if(!m->data)return;
    long result;
    __asm__ volatile("int $0x80":"=a"(result):"a"(91),"b"(m->data),"c"(m->bytes):"memory");
    m->data=0;
}
