// Only in the profiler build. Measure CPU consumed inside wait APIs, not wall time.
#include <asm/unistd_32.h>
static u32 leader, observing, nesting, sites;
static struct {const char *name; u32 pc,n; u64 ns;} site[1024];
static u64 thread_ns(void){
    struct {u32 sec, ns;} ts;
    if(sc3(__NR_clock_gettime,3 /* CLOCK_THREAD_CPUTIME_ID */,(long)&ts,0))sys_exit(2);
    return (u64)ts.sec*1000000000+ts.ns;
}
typedef struct {u32 slot; u64 start;} Scope;
static Scope enter_wait(const char *name,u32 pc){
    if(!observing || *(u32*)(cur_teb()+0x24)!=leader || nesting)return (Scope){0};
    nesting=1;
    u32 i=1;
    while(i<=sites && (site[i].pc!=pc || site[i].name!=name))i++;
    if(i>=sizeof(site)/sizeof(*site))sys_exit(3);
    if(i>sites){sites=i;site[i].pc=pc;site[i].name=name;}
    ++site[i].n;
    return (Scope){i,thread_ns()};
}
static void leave_wait(Scope *s){
    if(s->slot){site[s->slot].ns+=thread_ns()-s->start;nesting=0;}
}
#define WATCH(name) Scope scope __attribute__((cleanup(leave_wait)))=enter_wait(name,(u32)__builtin_return_address(0))
static void wait_frame(u32 f){
    if(f==START_FRAME){
        putstr("[wait] Present tid=");putdec(sys_gettid());putstr(" leader=");putdec(leader);putstr("\n");
        observing=1;
    }
    if(f==END_FRAME){
        observing=0;
        for(u32 i=1;i<=sites;i++){
            putstr("[wait] ");putstr(site[i].name);putstr(" ");puthex(site[i].pc);
            putstr(" calls=");putdec(site[i].n);putstr(" ns64=");puthex(site[i].ns>>32);
            putstr(" ");puthex(site[i].ns);putstr("\n");
        }
    }
}
