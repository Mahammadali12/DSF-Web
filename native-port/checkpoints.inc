/* Driver 1.04 replaces its 19,704-byte profile with CREATE_ALWAYS, then
 * writes 16 KiB and a tail. Keep the last checkpoint visible until close. */
enum { PROFILE_BYTES=19704 };
typedef struct {
    char path[512],temp[544];
    u32 written;
    int failed;
} PendingSave;
static PendingSave pending_saves[256];

static int profile_path(const char *path){
    const char *suffix="savegames/autosave.dat";
    u32 n=strlen_(path),m=strlen_(suffix);
    return n>=m&&(n==m||path[n-m-1]=='/')&&!strcasecmp_(path+n-m,suffix);
}

static long sync_file(long fd){
    long r;
    do r=sc3(118,fd,0,0);while(r==-4);
    return r;
}
static long open_save(PendingSave *save,const char *path,long flags){
    static u32 sequence;
    u32 n=strlen_(path);
    if(n>=sizeof save->path)return -36;
    memcpy_(save->path,path,n+1);
    memcpy_(save->temp,path,n);
    memcpy_(save->temp+n,".tmp-",5);
    save->failed=0;
    for(int attempt=0;attempt<32;attempt++){
        u32 tag[]={sys_gettid(),__sync_add_and_fetch(&sequence,1)};
        for(int i=0;i<16;i++)
            save->temp[n+5+i]="0123456789abcdef"[(tag[i/8]>>(4*(i%8)))&15];
        save->temp[n+21]=0;
        long fd=sys_open(save->temp,(flags&3)|0xc0,0600); /* O_CREAT | O_EXCL */
        if(fd!=-17)return fd;
    }
    return -17;
}
static int finish_save(PendingSave *save,long fd){
    u64 size=0;
    int complete=!save->failed&&save->written==PROFILE_BYTES&&
                 !sys_llseek(fd,0,0,&size,2)&&size==PROFILE_BYTES;
    if(complete&&sync_file(fd)<0)complete=0;
    if(sys_close(fd)<0)complete=0;
    if(!complete||sc3(38,(long)save->temp,(long)save->path,0)<0){
        sc3(10,(long)save->temp,0,0);
        putstr("[profile] Checkpoint write failed, previous save retained\n");
        return 0;
    }
    /* Persist the rename on filesystems that support directory fsync. */
    u32 i=strlen_(save->path);
    while(i&&save->path[i-1]!='/')i--;
    if(i)save->path[i-1]=0;
    long dir=sys_open(i?save->path:".",0x10000,0);
    if(dir<0||sync_file(dir)<0)putstr("[profile] Could not sync save directory\n");
    if(dir>=0)sys_close(dir);
    return 1;
}
