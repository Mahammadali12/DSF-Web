/* Movie ABI shared with the game's Bink 1 player. Keep the PE-visible
 * header (particularly ReadError at 0x1c and NumTracks at 0x38) intact. */
typedef struct {
    u32 w,h,frames,frame,last,rate,div,read_error;
    u32 open_flags,video_flags,reserved[126];
    u32 *buffers,started,base_frame,paused,muted,remote,tracks[32],skipped;
} Movie;
static int movie_player,audio_fd=-1;
static volatile u32 movie_lock;
static void resolve_win_path(const char*,char*,u32,int);
static int movie_handshake(void){
    u32 config[3]={0},args[]={0,(u32)config,sizeof(config),0x40};
    if(sc3(102,10,(long)args,0)!=sizeof(config)||config[0]!=0x324b4942)return 0;
    audio_fd=config[1];
    return config[2];
}
static int movie_io(void *data,u32 n,int receive){
    u8 *p=data;
    while(n){
        long r=receive?sys_read(0,p,n):sys_write(0,p,n);
        if(r==-4)continue;
        if(r<=0)return 0;
        p+=r;n-=r;
    }
    return 1;
}
static int request(Movie*m,u32 op,u32 arg){
    u32 msg[]={op,(u32)m,arg,m->muted};
    return movie_io(msg,sizeof(msg),0);
}
EXPORT(BinkOpen,void*)(const char*n,u32 f){
    if(!n)return 0;
    const u32 *hdr=(const u32*)n;
    Mapping file={0};
    u32 limit=256u<<20;
    if((hdr[0]&0xffffff)!=0x4b4942){
        char path[512];resolve_win_path(n,path,sizeof(path),0);
        long fd=sys_open(path,0,0);
        if(fd<0)return 0;
        long length=sys_lseek(fd,0,2);
        if(length<44||length>limit){sys_close(fd);return 0;}
        limit=length;file.bytes=length;
        file.data=sys_mmap(0,length,PROT_R,MAP_PRIV,fd,0);
        sys_close(fd);
        if((u32)file.data>=0xfffff001u)return 0;
        hdr=(u32*)file.data;
        putstr("[bink] ");putstr(path);putstr("\n");
    }
    Movie*m=0;
    u32 bytes=hdr[1]+8;
    if((hdr[0]&0xffffff)!=0x4b4942||bytes<44||bytes>limit||!hdr[2]||
       !hdr[5]||!hdr[6]||hdr[5]>4096||hdr[6]>4096||!hdr[7]||!hdr[8]||
       hdr[10]>32||bytes<44+12*hdr[10])goto done;
    m=xalloc(sizeof(Movie));if(!m)goto done;
    *m=(Movie){.w=hdr[5],.h=hdr[6],.frames=hdr[2],.frame=1,.rate=hdr[7],.div=hdr[8]};
    m->open_flags=f;m->video_flags=hdr[9];m->reserved[4]=hdr[10];
    memcpy_(m->tracks,hdr+11+2*hdr[10],4*hdr[10]);
    if(movie_player==1||(movie_player==2&&file.data)){
        spin_lock(&movie_lock);
        m->remote=request(m,1,bytes)&&movie_io((void*)hdr,bytes,0);
        spin_unlock(&movie_lock);
    }
    /* Let the game's normal end-of-movie callback update chapter state
     * even when the offline launcher skips decoding. */
    if(!movie_player && file.data){
        if(m->frames>12)m->frames=12;
        m->skipped=1;
    }
    m->read_error=!m->remote&&!m->skipped;
done:
    resource_free(&file);
    return m;
}
EXPORT(BinkClose,void)(Movie*m){
    if(!m||!m->remote)return;
    spin_lock(&movie_lock);
    request(m,3,0);m->remote=0;
    spin_unlock(&movie_lock);
    putstr("[bink] closed at ");putdec(m->frame);putstr("/");putdec(m->frames);putstr("\n");
}
EXPORT(BinkDoFrame,int)(Movie*m){
    if(!m||!m->buffers||(!m->remote&&!m->skipped))return 1;
    u32 *q=m->buffers;
    q[5]=(m->frame-1)&1;
    u32 *p=q+6+12*q[5];
    /* Check all locks before the decoder starts sending a frame. A partial
     * read would leave pixel data in front of the next protocol message. */
    int planes=(m->video_flags&0x100000)?4:3;
    if(q[1]!=m->w||q[2]!=m->h||q[3]!=(m->w+1)/2||q[4]!=(m->h+1)/2||
       !p[1]||p[2]<q[1]||!p[4]||p[5]<q[3]||!p[7]||p[8]<q[3]||
       (planes==4&&(!p[10]||p[11]<q[1]))){
        m->read_error=1;return 1;
    }
    if(m->skipped){
        for(int i=0;i<planes;i++,p+=3){
            int chroma=i==1||i==2;
            u32 width=chroma?q[3]:q[1],height=chroma?q[4]:q[2];
            for(u32 y=0;y<height;y++)
                memset_((void*)(p[1]+y*p[2]),chroma?128:i?0:16,width);
        }
        if(!m->started){m->started=now_ms();m->base_frame=m->frame;}
        m->last=m->frame;
        return 0;
    }
    spin_lock(&movie_lock);
    u32 ok=0;
    if(!request(m,2,m->frame)||!movie_io(&ok,4,1)||!ok)goto failure;
    for(int i=0;i<planes;i++,p+=3){
        /* Y, Cr, Cb and optional full-resolution alpha, each with its own pitch. */
        int chroma=i==1||i==2;
        u32 w=chroma?q[3]:q[1],h=chroma?q[4]:q[2];
        if(p[2]==w){
            if(!movie_io((void*)p[1],w*h,1))goto failure;
        }else for(u32 y=0;y<h;y++)if(!movie_io((void*)(p[1]+y*p[2]),w,1))goto failure;
    }
    spin_unlock(&movie_lock);
    if(!m->started){m->started=now_ms();m->base_frame=m->frame;}
    m->last=m->frame;return 0;
failure:
    spin_unlock(&movie_lock);m->read_error=1;return 1;
}
EXPORT(BinkNextFrame,void)(Movie*m){if(m->frame<m->frames)m->frame++;}
EXPORT(BinkWait,s32)(Movie*m){
    if(m->paused)return 1;
    if(!m->started||m->read_error)return 0;
    double target=(double)(m->frame-m->base_frame)*1000.0*m->div/m->rate;
    return (double)(now_ms()-m->started)<target;
}
EXPORT(BinkShouldSkip,s32)(void*h){return 0;}
EXPORT(BinkGoto,void)(Movie*m,u32 frame,s32 flags){
    if(m&&frame&&frame<=m->frames){m->frame=frame;m->started=0;}
}
EXPORT(BinkPause,void)(Movie*m,s32 pause){m->paused=pause;if(!pause)m->started=0;}
