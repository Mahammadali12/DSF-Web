// i386 freestanding timestamps. Shared buffer is dumped after the last sample.
#include <asm/unistd_32.h>
struct event { u64 wall,cpu; u32 tid,op,obj,pc,extra; };
static struct event events[1024*1024];
static volatile u32 used,live;
static inline u64 nsclock(u32 id){
    struct {u32 sec,nsec;} t;
    if(sc3(__NR_clock_gettime,id,(long)&t,0))sys_exit(9);
    return (u64)t.sec*1000000000+t.nsec;
}
static void note(u32 op,u32 obj,u32 pc,u32 extra){
    if(!live)return;
    u32 i=__sync_fetch_and_add(&used,1);
    if(i>=sizeof(events)/sizeof(*events))sys_exit(8);
    events[i]=(struct event){nsclock(1),nsclock(3),*(u32*)(cur_teb()+0x24),op,obj,pc,extra};
}
static void dump_notes(void){
    int fd=sys_open("events.bin",0101|01000,0600);
    u32 left=used*sizeof(*events);char *p=(char*)events;
    while(left){long n=sys_write(fd,p,left);if(n<=0)sys_exit(7);p+=n;left-=n;}
    sys_close(fd);
}
typedef struct {u32 op,obj,pc,extra;} Region;
static void ended(Region*r){note(r->op+1,r->obj,r->pc,r->extra);}
#define TRACE(kind,obj,extra) Region tr __attribute__((cleanup(ended)))={kind,(u32)(obj),(u32)__builtin_return_address(0),extra};note(kind,(u32)(obj),tr.pc,extra)
