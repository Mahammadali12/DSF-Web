/* Profile discovery changes directories and enumerates *.*. Keep a virtual
 * search directory so that asset reads still start at the installation. */
static char search_dir[512]=".";
static volatile u32 search_lock;

EXPORT(GetCurrentDirectoryA,u32)(u32 cap,char *out){
    spin_lock(&search_lock);
    u32 n=strlen_(search_dir);
    if(out && cap>n){
        for(u32 i=0;i<=n;i++)out[i]=search_dir[i]=='/'?'\\':search_dir[i];
    }else n++;
    spin_unlock(&search_lock);
    return n;
}
EXPORT(SetCurrentDirectoryA,int)(const char *path){
    char full[512],dir[512];
    if(!path || strlen_(path)>=sizeof full){SetLastError(3);return 0;}
    spin_lock(&search_lock);
    u32 n=0;
    if(*path && *path!='.' && *path!='\\' && *path!='/' && path[1]!=':'){
        n=strlen_(search_dir);
        if(n+1+strlen_(path)>=sizeof full)goto missing;
        memcpy_(full,search_dir,n);
        full[n++]='/';
    }
    if(!*path || !strcmp_(path,"\\") || !strcmp_(path,"/"))path=".";
    memcpy_(full+n,path,strlen_(path)+1);
    resolve_win_path(full,dir,sizeof dir,0);
    long fd=sys_open(dir,0x10000,0);
    if(fd<0)goto missing;
    sys_close(fd);
    memcpy_(search_dir,dir,strlen_(dir)+1);
    spin_unlock(&search_lock);
    return 1;
missing:
    spin_unlock(&search_lock);
    SetLastError(3);
    return 0;
}

static int match_name(const char *pattern,const char *name){
    if(!strcmp_(pattern,"*.*"))return 1;
    const char *star=0,*retry=0;
    while(*name){
        char p=*pattern,c=*name;
        if(p>='A'&&p<='Z')p+=32;
        if(c>='A'&&c<='Z')c+=32;
        if(p=='*'){star=++pattern;retry=name;}
        else if(p=='?'||p==c){pattern++;name++;}
        else if(star){pattern=star;name=++retry;}
        else return 0;
    }
    while(*pattern=='*')pattern++;
    return !*pattern;
}
enum { FIND_BASE=0x7000, FIND_COUNT=16 };
typedef struct {
    long fd;
    u32 pos,len;
    char pattern[260];
    u8 entries[2048];
} Search;
static Search searches[FIND_COUNT];
static int next_entry(Search *s,void *data){
    for(;;){
        if(s->pos>=s->len){
            long n=sys_getdents64(s->fd,s->entries,sizeof s->entries);
            if(n<=0)return 0;
            s->pos=0;s->len=n;
        }
        u8 *entry=s->entries+s->pos;
        u16 size=*(u16*)(entry+16);
        if(size<20 || size>s->len-s->pos)return 0;
        s->pos+=size;
        char *name=(char*)entry+19;
        if(!strcmp_(name,".")||!strcmp_(name,"..")||!match_name(s->pattern,name))continue;
        /* Linux i386 fstatat64. Use the directory fd so nested searches
         * remain valid after a subsequent SetCurrentDirectoryA. */
        u8 st[96];
        long result;
        __asm__ volatile("int $0x80":"=a"(result):"a"(300),"b"(s->fd),"c"(name),"d"(st),"S"(0):"memory");
        if(result<0)continue;
        u32 *fields=data;
        memset_(data,0,320); /* WIN32_FIND_DATAA */
        fields[0]=(*(u32*)(st+16)&0170000)==0040000?0x10:0x80;
        fields[7]=*(u32*)(st+48);
        fields[8]=*(u32*)(st+44);
        memcpy_((u8*)data+44,name,strlen_(name)+1);
        return 1;
    }
}
EXPORT(FindFirstFileA,u32)(const char *name,void *data){
    if(!name||!data||strlen_(name)>=512){SetLastError(87);return ~0u;}
    char path[512],dir[512];
    win_to_unix(name,path,sizeof path);
    char *pattern=path;
    for(char *p=path;*p;p++)if(*p=='/')pattern=p+1;
    if(!*pattern||strlen_(pattern)>=260){SetLastError(2);return ~0u;}
    spin_lock(&search_lock);
    u32 i=0,error=4;
    while(i<FIND_COUNT && searches[i].pattern[0])i++;
    if(i==FIND_COUNT)goto failed;
    if(pattern!=path){
        pattern[-1]=0;
        resolve_win_path(path,dir,sizeof dir,0);
    }else memcpy_(dir,search_dir,strlen_(search_dir)+1);
    Search *s=&searches[i];
    s->fd=sys_open(dir,0x10000,0);
    error=3;
    if(s->fd<0)goto failed;
    memcpy_(s->pattern,pattern,strlen_(pattern)+1);
    s->pos=s->len=0;
    if(next_entry(s,data)){
        spin_unlock(&search_lock);
        return FIND_BASE+i;
    }
    sys_close(s->fd);
    s->pattern[0]=0;
    error=2;
failed:
    spin_unlock(&search_lock);
    SetLastError(error);
    return ~0u;
}
EXPORT(FindNextFileA,int)(u32 handle,void *data){
    u32 i=handle-FIND_BASE;
    spin_lock(&search_lock);
    int valid=i<FIND_COUNT && searches[i].pattern[0] && data;
    int ok=valid && next_entry(&searches[i],data);
    spin_unlock(&search_lock);
    if(!ok)SetLastError(valid?18:6);
    return ok;
}
EXPORT(FindClose,int)(u32 handle){
    u32 i=handle-FIND_BASE;
    spin_lock(&search_lock);
    int valid=i<FIND_COUNT && searches[i].pattern[0];
    if(valid){
        sys_close(searches[i].fd);
        searches[i].pattern[0]=0;
    }
    spin_unlock(&search_lock);
    if(!valid)SetLastError(6);
    return valid;
}
