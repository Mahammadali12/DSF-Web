extern void install_diff(void);
extern void report_diff(void);
u32 current_frame(void){return frame_number;}
void stop_game(void){sys_exit(88);}
void bounds(u32 *lo,u32 *hi){
    u32 b[2];
    int fd=sys_open("batch",0,0);
    if(fd<0 || sys_read(fd,b,8)!=8)stop_game();
    sys_close(fd);
    *lo=b[0];*hi=b[1];
    putstr("[diff] IDs ");putdec(*lo);putstr(" through ");putdec(*hi);putstr("\n");
}
void report(const void *data,u32 size,u32 why){
    const char*file=why?"error.bin":"diff.bin";
    int fd=sys_open(file,1|64|512,0600);
    if(fd<0 || sys_write(fd,data,size)!=size)stop_game();
    sys_close(fd);
    putstr("[diff] snapshot frame=");putdec(frame_number);putstr(" mismatch=");putdec(why);putstr("\n");
}
