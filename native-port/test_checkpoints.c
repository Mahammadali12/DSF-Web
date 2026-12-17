/* Exercise the actual i386 file shims, using only a private scratch dir. */
#define _start loader_start
#include "peloader.c"
#undef _start
#define CHECK(x) do { if(!(x)){putstr("FAIL " #x "\n");sys_exit(1);} } while(0)

static const char file[]="savegames/autosave.dat";
static u8 bytes[PROFILE_BYTES];

static u32 writer(void){
    u32 h=CreateFileA(file,0x40000000,0,0,2,0,0);
    CHECK(h!=~0u);
    return h;
}
static void verify(u8 value){
    u32 h=CreateFileA("SAVEGAMES\\AUTOSAVE.DAT",0x80000000,0,0,3,0,0),n;
    u64 size;
    CHECK(h!=~0u&&GetFileSizeEx(h,&size)&&size==PROFILE_BYTES);
    u8 block[4096];
    u32 count=0;
    do {
        CHECK(ReadFile(h,block,sizeof block,&n,0));
        for(u32 i=0;i<n;i++)CHECK(block[i]==value);
        count+=n;
    }while(n);
    CHECK(count==PROFILE_BYTES&&CloseHandle(h));
}
void _start(void){
    setup_tls();
    char dir[]="/tmp/dsf-checkpoint-00000000";
    u32 tid=sys_gettid();
    for(u32 i=0;i<8;i++)dir[sizeof dir-2-i]="0123456789abcdef"[(tid>>(4*i))&15];
    CHECK(!sys_mkdir(dir,0700)&&!sc3(12,(long)dir,0,0));
    CHECK(profile_path(file)&&!profile_path("notsavegames/autosave.dat"));
    CHECK(!profile_path("savegames/autosave.dat.tmp"));
    u32 h=writer(),n;
    memset_(bytes,0x42,sizeof bytes);
    CHECK(WriteFile(h,bytes,sizeof bytes,&n,0)&&n==sizeof bytes);
    CHECK(CloseHandle(h));
    verify(0x42);
    memset_(bytes,0x55,sizeof bytes);
    h=writer();
    CHECK(WriteFile(h,bytes,16384,&n,0)&&n==16384);
    CHECK(FlushFileBuffers(h));
    verify(0x42);
    CHECK(!CloseHandle(h));
    verify(0x42);
    h=writer();
    CHECK(WriteFile(h,bytes,sizeof bytes,&n,0));
    CHECK(SetFilePointer(h,4096,0,0)==4096&&SetEndOfFile(h));
    u64 length;
    CHECK(GetFileSizeEx(h,&length)&&length==4096);
    CHECK(SetFilePointer(h,PROFILE_BYTES,0,0)==PROFILE_BYTES&&SetEndOfFile(h));
    CHECK(!CloseHandle(h));
    verify(0x42);
    h=writer();
    CHECK(SetFilePointer(h,16384,0,0)==16384);
    CHECK(WriteFile(h,bytes+16384,sizeof bytes-16384,&n,0));
    CHECK(GetFileSizeEx(h,&length)&&length==PROFILE_BYTES);
    CHECK(!CloseHandle(h));
    verify(0x42);
    h=writer();
    CHECK(WriteFile(h,bytes,16384,&n,0));
    u32 ov[]={0,0,16384,0,0};
    CHECK(WriteFile(h,bytes+16384,sizeof bytes-16384,&n,ov));
    CHECK(ov[1]==n&&n==sizeof bytes-16384);
    verify(0x42);
    CHECK(CloseHandle(h));
    verify(0x55);
    CHECK(!FlushFileBuffers(h)&&GetLastError()==6);
    CHECK(!sc3(10,(long)file,0,0));
    CHECK(!sc3(40,(long)"savegames",0,0));
    CHECK(!sc3(12,(long)"/tmp",0,0)&&!sc3(40,(long)dir,0,0));
    putstr("Checkpoint replacement and interrupted write tests passed\n");
    sys_exit(0);
}
