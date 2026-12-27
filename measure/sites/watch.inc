// First-hit coverage for the private i386 measurement process. Install
// before PE TLS callbacks. Restore the byte and replay the instruction.
static struct {u32 pc,byte,hit;} points[]={
#include "points.h"
};
static int hit_fd;
static void first_hit(int sig,u32 *info,u8 *uc){
    u32 *sc=(u32*)(uc+0x14),pc=sc[14]-1;
    for(u32 i=0;i<sizeof(points)/sizeof(*points);i++){
        if(points[i].pc!=pc)continue;
        if(!__sync_lock_test_and_set(&points[i].hit,1)){
            u32 record[]={pc,sys_gettid(),sc[11],sc[10],sc[7],frame_number};
            if(sys_write(hit_fd,record,sizeof record)!=sizeof record)sys_exit(94);
        }
        if(points[i].byte==0xcc)sys_exit(95); // a guest breakpoint
        *(volatile u8*)pc=points[i].byte;
        sc[14]=pc;
        return;
    }
    sys_exit(96);
}
static void watch_points(void){
    hit_fd=sys_open("hits.bin",1|64|128,0600);
    if(hit_fd<0)sys_exit(91);
    struct { void *handler; u32 flags; void *restorer; u32 mask[2]; } sa={first_hit,4,0,{0,0}};
    long r;
    __asm__ volatile("int $0x80":"=a"(r):"a"(174),"b"(5),"c"(&sa),"d"(0),"S"(8):"memory");
    if(r)sys_exit(92);
    for(u32 i=0;i<sizeof(points)/sizeof(*points);i++){
        volatile u8 *p=(u8*)points[i].pc;
        if(*p!=points[i].byte)sys_exit(93);
        *p=0xcc;
    }
    putstr("[probe] armed ");putdec(sizeof(points)/sizeof(*points));putstr("\n");
}
