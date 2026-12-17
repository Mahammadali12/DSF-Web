/* Freestanding i386 smoke test. No PE image or display needed. */
#define _start loader_start
#include "peloader.c"
#undef _start
#define CHECK(x) do { if(!(x)){putstr("FAIL " #x "\n");sys_exit(1);} } while(0)
void _start(void){
    void *t,*v,*b,*p;
    u32 a[2],c[2],desc[8],box[]={1,2,4,4};
    CHECK(!dev_CreateTexture(0,16,8,0,0,21,1,&t,0));
    CHECK(tex_GetLevelCount(t)==5);
    CHECK(!tex_GetSurfaceLevel(t,1,&v));
    CHECK(!sfc_GetDesc(v,desc)&&desc[6]==8&&desc[7]==4);
    CHECK(!tex_LockRect(t,1,a,0,0)&&a[0]==32&&a[1]);
    *(u32*)(a[1]+68)=123;
    tex_UnlockRect(t,1);
    CHECK(res_Release(t)==1);
    CHECK(!sfc_LockRect(v,c,box,0)&&c[0]==32&&c[1]==a[1]+68);
    CHECK(*(u32*)c[1]==123);
    sfc_UnlockRect(v);
    CHECK(!res_Release(v));
    CHECK(!dev_CreateTexture(0,7,5,1,0,0x31545844,0,&t,0));
    CHECK(!tex_LockRect(t,0,a,0,0)&&a[0]==16);
    CHECK(tex_LockRect(t,1,c,0,0)!=0);
    CHECK(!res_Release(t));
    CHECK(!dev_CreateVertexBuffer(0,64,0,0,0,&b,0));
    CHECK(!vb_Lock(b,32,32,&p,0)&&p);
    CHECK(vb_Lock(b,32,33,&p,0)!=0);
    CHECK(!res_Release(b));
    /* A cached CTAB register must still observe later effect writes. */
    u32 param=27,words[4]={0},*slots[]={0,&param,0,0};
    ConstantMap map={slots,1,0};
    CHECK(fill_constants(&map,words)==1&&words[1]==27);
    param=58;
    CHECK(fill_constants(&map,words)==1&&words[1]==58&&words[0]==0);
    /* Synthetic FXLC: multiply xyz by a scalar, then dot against xyz. */
    u32 data[]={0x40000000,0x3f800000,0x40000000,0x40400000};
    u32 *src[]={data,data+1,data+2,data+3};
    u32 program[]={0xa0500003,2, 0,2,0, 0,2,1, 0,7,0,
                   0x50000003,2, 0,7,0, 0,2,1, 0,4,0};
    PreShader pre={.inputs={src,1,0},.program=program,.instructions=2};
    map.pre=&pre;
    CHECK(fill_constants(&map,words)==1&&words[0]==0x41e00000); /* 28 */
    data[0]=0x3f800000;
    CHECK(fill_constants(&map,words)==1&&words[0]==0x41600000); /* 14 */
    CHECK(pre_exp2(-2)==0.25 && pre_floor(-0.25)==-1);
    u32 bad[]={0,0xfffefffe,0x53455250},size;
    CHECK(!comment(bad,3,0x53455250,&size));
    set_sampler(0,2,1,3);set_sampler(0,2,6,2);set_sampler(0,2,1,1);
    CHECK(sampler[2]==(1|(2<<15)));
    /* A DirectSound lock crossing the end of the stereo ring. */
    u8 ring[16];u32 first,second;void *tail,*head;
    DSBUF_OBJ ds={.buf=ring,.buf_sz=sizeof(ring)};
    CHECK(!dsb_Lock(&ds,12,8,&tail,&first,&head,&second,0));
    CHECK(tail==ring+12&&head==ring&&first==4&&second==4);
    CHECK(dsb_Lock(&ds,12,20,&tail,&first,&head,&second,0)!=0);
    /* Bink's registered frame buffers use rounded-up chroma dimensions. */
    Movie movie={.w=321,.h=181,.frames=3,.frame=1};
    u32 fb[30]={0};
    CHECK((u8*)&movie.read_error-(u8*)&movie==0x1c);
    BinkGetFrameBuffersInfo(&movie,fb);
    CHECK(fb[0]==2&&fb[3]==161&&fb[4]==91&&fb[6]&&fb[18]);
    CHECK(!fb[15]&&!fb[27]);
    movie.video_flags=0x100000;
    BinkGetFrameBuffersInfo(&movie,fb);
    CHECK(fb[15]==1&&fb[27]==1);
    BinkNextFrame(&movie);CHECK(movie.frame==2);
    BinkGoto(&movie,1,0);CHECK(movie.frame==1);
    /* Up arrow, including DirectInput peek vs. consume. */
    u8 state[256];
    keys.vk[38]=200;keys.scan[200]=128;
    CHECK(GetAsyncKeyState(38)==-32768);
    CHECK(!did_GetDeviceState(keyboard_object,256,state)&&state[200]==128);
    queue_input(&keyboard_queue,200,128);
    u32 events[5],n=1;
    CHECK(!did_GetDeviceData(keyboard_object,20,events,&n,1)&&n==1&&keyboard_queue.head==0);
    CHECK(!did_GetDeviceData(keyboard_object,20,events,&n,0)&&n==1&&keyboard_queue.head==1);
    CHECK(events[0]==200&&events[1]==128);
    keys.motion[0]=-11;keys.motion[2]=120;keys.buttons[0]=128;
    CHECK(!did_GetDeviceState(mouse_object,20,events));
    CHECK((s32)events[0]==-11&&events[2]==120&&events[3]==128);
    CHECK(!did_GetDeviceState(mouse_object,16,events)&&!events[0]&&events[3]==128);
    queue_input(&mouse_queue,12,128);
    CHECK(!did_GetDeviceData(mouse_object,20,events,&n,0)&&n==1&&events[0]==12&&events[1]==128);
    /* The temporary level during loading must not trigger the repair. */
    ShiftCamera camera={.vtable=0xe2e038,.owner=1,.active=1,.current=7,
                        .target=7,.last=7,.progress=1.0f};
    CHECK((u8*)&camera.target-(u8*)&camera==0x18);
    CHECK((u8*)&camera.progress-(u8*)&camera==0x28);
    CHECK(!recover_shift(&camera));
    camera.previous=2;
    camera.level=7.0f;
    camera.target=3;
    CHECK(!recover_shift(&camera)&&camera.current==7&&camera.target==3);
    camera.target=7;
    camera.progress=0.5f;
    CHECK(!recover_shift(&camera));
    camera.progress=1.0f;
    CHECK(recover_shift(&camera)&&camera.current==2&&camera.target==2&&camera.level==2.0f);
    CHECK(!recover_shift(&camera));
    setup_tls();
    CHECK(match_name("*.*","Player")&&match_name("*.DAT","autosave.dat"));
    CHECK(!match_name("*.dat","graphics.ini"));
    CHECK(SetCurrentDirectoryA(".\\NATIVE-PORT"));
    u32 entry[81]={0};
    entry[80]=0xcafef00d;
    u32 search=FindFirstFileA("*.INC",entry);
    CHECK(search!=~0u);
    CHECK(SetCurrentDirectoryA("."));
    int found=0;
    do {
        CHECK(entry[80]==0xcafef00d);
        CHECK(entry[0]==0x80&&entry[8]>0);
        if(!strcmp_((char*)entry+44,"find_files.inc"))found=1;
    }while(FindNextFileA(search,entry));
    CHECK(found&&GetLastError()==18&&FindClose(search));
    CHECK(!FindNextFileA(search,entry)&&GetLastError()==6);
    search=FindFirstFileA("native-port",entry);
    CHECK(search!=~0u&&entry[0]==0x10&&FindClose(search));
    putstr("Resource, shader, sound, movie, input, Shift camera and profile lookup tests passed\n");
    sys_exit(0);
}
