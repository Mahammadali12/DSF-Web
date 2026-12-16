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
    ConstantMap map={slots,1};
    CHECK(fill_constants(&map,words)==1&&words[1]==27);
    param=58;
    CHECK(fill_constants(&map,words)==1&&words[1]==58&&words[0]==0);
    /* Up arrow, including DirectInput peek vs. consume. */
    u8 state[256];
    keys.vk[38]=200;keys.scan[200]=128;
    CHECK(GetAsyncKeyState(38)==-32768);
    CHECK(!did_GetDeviceState(keyboard_object,256,state)&&state[200]==128);
    key_events[0][0]=200;key_events[0][1]=128;key_tail=1;
    u32 events[5],n=1;
    CHECK(!did_GetDeviceData(keyboard_object,20,events,&n,1)&&n==1&&key_head==0);
    CHECK(!did_GetDeviceData(keyboard_object,20,events,&n,0)&&n==1&&key_head==1);
    CHECK(events[0]==200&&events[1]==128);
    putstr("Resource, constant and input tests passed\n");
    sys_exit(0);
}
