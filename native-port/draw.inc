#include "bridge.h"
static u32 frame_number,graphics,g_vdecl_cur;
static D3DOBJ *color_surface,*depth_surface,*textures[16];
static int scissor[4]={0,0,1280,720};
static Viewport viewport={0,0,1280,720,0,1};
static void send_header(u32,u32,u32);
static void send_bytes(const void*,u32);
static void bind_surface(u32 op,D3DOBJ **slot,D3DOBJ *surface){
    D3DOBJ *old=*slot;
    if(surface)res_AddRef(surface);
    *slot=surface;
    if(graphics){
        D3DOBJ *t=surface&&surface->kind==0x21?(D3DOBJ*)surface->pad[0]:surface;
        ImageInfo info={0};
        if(t)info=(ImageInfo){t->pad[0],t->pad[1],t->pad[3]};
        send_header(op,t&&t->kind!=0x20?(u32)t:0,sizeof(info));
        send_bytes(&info,sizeof(info));
    }
    if(old)res_Release(old);
}
static long STDCALL bind_target(void*s,u32 index,D3DOBJ*t){
    if(index)return t?0x8876086c:0;
    if(!t)return 0x8876086c;
    D3DOBJ *image=t->kind==0x21?(D3DOBJ*)t->pad[0]:t;
    u32 mip=t->kind==0x21?t->pad[1]:0;
    u32 w=image->pad[0]>>mip,h=image->pad[1]>>mip;
    viewport=(Viewport){0,0,w?w:1,h?h:1,0,1};
    scissor[0]=scissor[1]=0;
    scissor[2]=viewport.width;scissor[3]=viewport.height;
    bind_surface(TARGET,&color_surface,t);
    return 0;
}
static long STDCALL bind_depth(void*s,D3DOBJ*t){
    bind_surface(DEPTH_TARGET,&depth_surface,t);
    return 0;
}
static D3DOBJ *stream0,*indices,*texture0;
static u32 stream_offset,stream_stride;
typedef struct {D3DOBJ *buffer;u32 offset,stride;} VertexStream;
static VertexStream extra_stream[15];
static u32 rs[256]={[7]=1,[14]=1,[19]=2,[20]=1,[22]=3,[23]=4,[25]=8,[168]=15,[171]=1,[53]=1,[54]=1,[55]=1,[56]=8,[58]=~0u,[59]=~0u};
static Input keys;
typedef struct {u32 events[256][5],head,tail;} InputQueue;
static InputQueue keyboard_queue,mouse_queue;
static u32 now_ms(void);
static u32 wndproc;
static u32 msg_queue[256][7],msg_head,msg_tail;

static void write_all(const void *src,u32 n){
    const u8 *p=src;
    while(n){
        long sent=sys_write(1,p,n);
        if(sent<=0)sys_exit(1);
        n-=sent;p+=sent;
    }
}
/* Batch command headers, constants and small meshes into a single write.
 * Large uploads go straight to the socket. */
static u8 commands[262144];
static void send_chunk(const void *p,u32 n){
    if(!n)return;
    if(graphics==2)write_all(&n,4);
    write_all(p,n);
}
static u32 buffered;
static void flush_commands(void){
    send_chunk(commands,buffered);
    buffered=0;
}
static void send_bytes(const void *src,u32 n){
    if(n>sizeof(commands)-buffered)flush_commands();
    if(n>=sizeof(commands)){send_chunk(src,n);return;}
    void *dst=commands+buffered;
    buffered+=n;
    __asm__ volatile("rep movsb":"+D"(dst),"+S"(src),"+c"(n)::"memory");
}
static void send_header(u32 op,u32 id,u32 size){
    Header h={op,id,size};send_bytes(&h,sizeof(h));
}
static void push_msg(u32 msg,u32 vk,u32 lp){
    if(msg_tail-msg_head==256)return;
    u32 *m=msg_queue[msg_tail++&255];
    m[0]=g_hwnd;m[1]=msg;m[2]=vk;m[3]=lp;
}
static void queue_input(InputQueue *q,u32 offset,u32 data){
    if(q->tail-q->head>=256)q->head++;
    u32 *ev=q->events[q->tail&255];
    ev[0]=offset;ev[1]=data;ev[2]=now_ms();ev[3]=++q->tail;ev[4]=~0u;
}
static void flip(void){
    if(!graphics)return;
    send_header(FLIP,frame_number,0);flush_commands();
    if(graphics==2){u32 end=0;write_all(&end,4);}
    if(frame_number==3){push_msg(0x1c,1,0);push_msg(6,1,0);push_msg(7,0,0);}
    Input next;
    for(u32 i=0;i<sizeof(next);){
        long got=sys_read(1,(u8*)&next+i,sizeof(next)-i);
        if(got<=0)sys_exit(1);
        i+=got;
    }
    if(next.quit)sys_exit(0);
    for(u32 i=1;i<256;i++)if(next.vk[i]!=keys.vk[i]){
        u32 scan=next.vk[i]?next.vk[i]:keys.vk[i];
        push_msg(next.vk[i]?0x100:0x101,i,1|((scan&127)<<16)|((scan&128)<<17)|(next.vk[i]?0:0xc0000000));
    }
    for(u32 i=1;i<256;i++)if(next.scan[i]!=keys.scan[i])
        queue_input(&keyboard_queue,i,next.scan[i]);
    for(u32 i=0;i<3;i++)if(next.motion[i])
        queue_input(&mouse_queue,4*i,next.motion[i]);
    for(u32 i=0;i<8;i++)if(next.buttons[i]!=keys.buttons[i])
        queue_input(&mouse_queue,12+i,next.buttons[i]);
    keys=next;
}
/* Three bits per state, with zero reserved for the host's default. */
static u32 sampler[16];
static long STDCALL set_sampler(void*s,u32 slot,u32 k,u32 value){
    if(slot<16&&k>=1&&k<=7&&k!=4){
        u32 shift=(k-1)*3;
        sampler[slot]=(sampler[slot]&~(7u<<shift))|((value&7)<<shift);
    }
    return 0;
}
static long STDCALL set_state(void*s,u32 k,u32 value){
    if(k<256)rs[k]=value;
    return 0;
}
static long STDCALL bind_stream(void*s,u32 slot,D3DOBJ*vb,u32 offset,u32 stride){
    if(slot>=16||stride>2048)return 0x8876086c;
    if(!slot){stream0=vb;stream_offset=offset;stream_stride=stride;}
    else extra_stream[slot-1]=(VertexStream){vb,offset,stride};
    return 0;
}
static long STDCALL bind_indices(void*s,D3DOBJ*ib){indices=ib;return 0;}
static long STDCALL bind_texture(void*s,u32 slot,D3DOBJ*t){if(slot<16)textures[slot]=t;if(!slot)texture0=t;return 0;}
static u32 primitive_size(u32 type,u32 count){
    switch(type){
        case 1:return count;case 2:return count*2;case 3:return count+1;
        case 4:return count*3;case 5:case 6:return count+2;
        default:return 0;
    }
}
/* DXT levels are contiguous in the wire message. Each level occupies
 * whole 4x4 blocks, even below four texels. Keep the game's authored
 * lower-resolution images when streaming supplies them. */
static u32 upload_levels(D3DOBJ *t,u32 *size){
    u32 n=1,w=t->pad[0],h=t->pad[1];
    *size=t->levels[0].bytes;
    if((t->pad[3]&0xffffff)!=0x545844)return n;
    while(n<16&&(w>1||h>1)&&t->levels[n].data){
        w=w>1?w/2:1;h=h>1?h/2:1;
        u32 bytes=((w+3)/4)*((h+3)/4)*(t->pad[3]==0x31545844?8:16);
        if(t->levels[n].bytes!=bytes||*size>0x0ffffff0u-bytes)break;
        *size+=bytes;
        n++;
    }
    return n;
}
static void upload(D3DOBJ*t){
    Mapping *m=&t->levels[0];
    if(!m->data||t->uploaded)return;
    if(t->kind==0x31||t->kind==0x32){
        send_header(UPLOAD_DDS,(u32)t,m->bytes);send_bytes(m->data,m->bytes);
        t->uploaded=1;
        return;
    }
    ImageInfo info={t->pad[0],t->pad[1],t->pad[3]};
    u32 bytes,levels=upload_levels(t,&bytes);
    send_header(UPLOAD,(u32)t,sizeof(info)+bytes);
    send_bytes(&info,sizeof(info));
    for(u32 level=0;level<levels;level++)send_bytes(m[level].data,m[level].bytes);
    t->uploaded=1;
}
/* Resolve CTAB constant register layouts against the effect parameters. */
static u32 map_constants(Effect*fx,u32 *code,u32 size,ConstantMap *map){
    u32 *sources[1024]={0};
    u32 used=0;
    if(!code||size<12)return 0;
    for(u32 *p=code+1;p+2<code+size/4&&(*p&65535)==65534;p+=1+(*p>>16)){
        u32 len=(*p>>16);
        if(!len||len>size/4-(p-code)-1||p[1]!=0x42415443||len<8)continue;
        u8 *base=(u8*)(p+2);
        u32 *h=(u32*)base,bytes=(len-1)*4;
        if(h[4]>=bytes||h[3]>(bytes-h[4])/20)return 0;
        for(u32 i=0;i<h[3];i++){
            u32 *c=(u32*)(base+h[4]+i*20);
            u32 first=c[1]>>16,n=c[2]&65535;
            if((c[1]&65535)!=2||n+first>256||c[0]>=bytes||c[3]>bytes-16)continue;
            u16 *td=(u16*)(base+c[3]);
            Parameter *param=fx_name(fx,0,(char*)(base+c[0]));
            if(!param)continue;
            if(first+n>used)used=first+n;
            u32 *data=(u32*)param->value,total=param->desc.bytes/4;
            u32 rows=td[2],cols=td[3];
            if(!rows||!cols||rows>4||cols>4)continue;
            for(u32 j=0;j<n;j++)for(u32 k=0;k<4;k++){
                u32 src=j*cols+k;
                if(td[0]==3){
                    if(k>=rows)continue;
                    src=j/cols*rows*cols+k*cols+j%cols;
                }else if(k>=cols)continue;
                if(src<total)sources[(first+j)*4+k]=data+src;
            }
        }
        break;
    }
    if(used){
        map->words=xalloc(used*16);
        if(!map->words)sys_exit(2);
        memcpy_(map->words,sources,used*16);
    }
    map->count=used;
    return used;
}
#include "preshader.inc"
/* Parameters own stable backing storage. A register points at its current
 * source, so per-object updates need no string lookup or CTAB parsing. */
static u32 fill_constants(const ConstantMap *map,u32 *dest){
    for(u32 i=0;i<map->count*4;i++)
        dest[i]=map->words[i]?*map->words[i]:0;
    if(map->pre)run_pre(map->pre,dest);
    return map->count;
}
static void program_upload(Effect*fx){
    if(fx->sent)return;
    bind_stage(fx,fx->vs,fx->vsBytes,&fx->vertex);
    bind_stage(fx,fx->ps,fx->psBytes,&fx->pixel);
    ProgramSize sizes={fx->vsBytes,fx->psBytes,fx->length};
    send_header(PROGRAM,(u32)fx,sizeof(sizes)+sizes.vs+sizes.ps);
    send_bytes(&sizes,sizeof(sizes));
    send_bytes(fx->vs,sizes.vs);send_bytes(fx->ps,sizes.ps);
    fx->sent=1;
}
/* The game frequently stores a second set of attributes separately. Slice
 * all of them with the same base vertex as the compacted position data. */
static u32 vertex_blocks(Pipeline *p,u32 first,u32 nv,const u8 **blocks){
    u32 bytes=0;
    for(u32 i=0;i<p->declCount;i++){
        u32 slot=p->decl[i].stream;
        if(!slot||slot>=16||p->extraStride[slot-1])continue;
        VertexStream *s=&extra_stream[slot-1];
        if(!s->buffer||!s->stride)continue;
        Mapping *m=s->buffer->levels;
        u64 start=s->offset+(u64)first*s->stride;
        if(!m->data||start+(u64)nv*s->stride>m->bytes)continue;
        blocks[slot-1]=m->data+(u32)start;
        p->extraStride[slot-1]=s->stride;
        bytes+=nv*s->stride;
    }
    return bytes;
}
#include "web_geometry.inc"
static void record_draw(u32 type,const u8 *v,u32 stride,u32 nv,const u8*idx,u32 count,u32 element,u32 min,u32 first){
    draw_calls++;
    if(!graphics||!v||!nv||!stride||stride>256||nv>262144||count>1048576)return;
    if(texture0)upload(texture0);
    Batch b={type,stride,nv,count,element,rs[27],rs[19],rs[20],rs[15],rs[24],
             0,0,{1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1},{1,1,1,1},{0}};
    if(active_effect){
        b.effect=active_effect->length;
        if(b.effect==3644||b.effect==2788||b.effect==3180)for(u32 i=0;i<active_effect->count;i++){
            Parameter*p=active_effect->params+i;
            const char *name=p->desc.name;
            if((!strcmp_(name,"g_2dSpritePageTransform")||!strcmp_(name,"g_ObjectToScreen"))&&p->desc.bytes>=64)
                memcpy_(b.transform,p->value,64);
            if(!strcmp_(name,"g_vec4TintColour1_Alpha")&&p->desc.bytes>=16){
                b.mesh=b.effect==3644;memcpy_(b.tint,p->value,16);
            }
            if(!strcmp_(name,"g_vec3TintColour2")&&p->desc.bytes>=12)memcpy_(b.mode,p->value,12);
        }
    }
    Pipeline state={0};
    state.colorMask=rs[168];state.blendOp=rs[171];
    state.scissor=rs[174];
    if(state.scissor)memcpy_(state.clip,scissor,sizeof(scissor));
    memcpy_(&state.slopeBias,&rs[175],4);
    memcpy_(&state.depthBias,&rs[195],4);
    state.cull=rs[22];state.zfunc=rs[23];state.alphaFunc=rs[25];
    memcpy_(state.sampler,sampler,sizeof(sampler));
    for(unsigned i=0;i<8;i++)state.stencil[i]=rs[52+i];
    u32 vc[1024],pc[1024];
    if(active_effect&&active_effect->vs&&active_effect->ps&&!b.mesh&&b.effect!=3180&&b.effect!=2788){
        program_upload(active_effect);
        state.shader=(u32)active_effect;
        D3DOBJ *decl=(void*)g_vdecl_cur;
        if(decl&&decl->pad[0]<=16){
            state.declCount=decl->pad[0];
            memcpy_(state.decl,(void*)decl->pad[1],state.declCount*8);
        }
        state.ztest=rs[7];state.zwrite=rs[14];
        for(int i=0;i<16;i++)if(textures[i]){
            upload(textures[i]);state.textures[i]=(u32)textures[i];
        }
        state.vc=fill_constants(&active_effect->vertex,vc);
        state.pc=fill_constants(&active_effect->pixel,pc);
    }
    const u8 *blocks[15];
    u32 extra=first==~0u?0:vertex_blocks(&state,first,nv,blocks);
    if(extra>128u*1024*1024)return;
    u32 geometry=stride*nv+extra+count*element+4;
    u32 tag=graphics==2?geometry_slot(&state,&b,v,blocks,min,idx,geometry):0;
    int reuse=tag && !(tag&0x80000000u);
    u32 bytes=sizeof(state)+16*(state.vc+state.pc)+sizeof(b)+(reuse?0:geometry);
    send_header(tag?WEB_DRAW:DRAW,(u32)texture0,bytes+(tag?4:0));
    if(tag)send_bytes(&tag,4);
    send_bytes(&state,sizeof(state));send_bytes(vc,state.vc*16);send_bytes(pc,state.pc*16);
    send_bytes(&b,sizeof(b));
    if(reuse)return;
    send_bytes(v,stride*nv);
    if(extra)for(u32 i=0;i<15;i++)
        if(state.extraStride[i])send_bytes(blocks[i],state.extraStride[i]*nv);
    send_bytes(&min,4);
    if(count)send_bytes(idx,count*element);
}
static long STDCALL draw_indexed(void*s,u32 type,u32 base,u32 min,u32 nv,u32 start,u32 count){
    u32 n=primitive_size(type,count);
    if(!indices||!stream0||!stream_stride||!n)return 0;
    u32 el=indices->pad[1]==102?4:2;
    Mapping *ib=indices->levels,*vb=stream0->levels;
    u64 off=stream_offset+(u64)(base+min)*stream_stride;
    if(off>=vb->bytes)return 0;
    u32 available=(vb->bytes-(u32)off)/stream_stride;
    if(((u64)start+n)*el>ib->bytes)return 0;
    /* Dynamic buffers often advertise the entire capacity. Transfer only
       the vertices actually addressed by this group of primitives. */
    u32 low=~0u,high=0;
    for(u32 i=0;i<n;i++){
        u32 index=el==4?((u32*)ib->data)[start+i]:((u16*)ib->data)[start+i];
        if(index<low)low=index;
        if(index>high)high=index;
    }
    if(low<min||high-min>=available)return 0;
    off+=(u64)(low-min)*stream_stride;min=low;nv=high-low+1;
    if(off+(u64)nv*stream_stride<=vb->bytes&&((u64)start+n)*el<=ib->bytes)
        record_draw(type,vb->data+(u32)off,stream_stride,nv,ib->data+start*el,n,el,min,base+min);
    return 0;
}
static long STDCALL draw_arrays(void*s,u32 type,u32 start,u32 count){
    u32 n=primitive_size(type,count);
    if(stream0&&stream_offset+((u64)start+n)*stream_stride<=stream0->levels->bytes)
        record_draw(type,stream0->levels->data+stream_offset+start*stream_stride,stream_stride,n,0,0,0,0,start);
    return 0;
}
static long STDCALL draw_up(void*s,u32 type,u32 count,void*data,u32 stride){
    record_draw(type,data,stride,primitive_size(type,count),0,0,0,0,~0u);
    stream0=0;return 0;
}
static long STDCALL draw_indexed_up(void*s,u32 type,u32 min,u32 nv,u32 count,void*idx,u32 fmt,void*data,u32 stride){
    record_draw(type,(u8*)data+min*stride,stride,nv,idx,primitive_size(type,count),fmt==102?4:2,min,~0u);
    stream0=indices=0;return 0;
}
static u32 target_id(D3DOBJ*s){
    if(!s||s->kind==0x20)return 0;
    return s->kind==0x21?s->pad[0]:(u32)s;
}
static long STDCALL set_viewport(void *device,const Viewport *rect){
    if(!rect||!rect->width||!rect->height)return 0x8876086c;
    viewport=*rect;
    if(graphics){send_header(VIEWPORT,0,sizeof(viewport));send_bytes(rect,sizeof(viewport));}
    return 0;
}
static long STDCALL get_viewport(void *device,Viewport *out){
    if(!out)return 0x8876086c;
    *out=viewport;
    return 0;
}
static long STDCALL set_scissor(void *device,const int *rect){
    if(!rect||rect[2]<rect[0]||rect[3]<rect[1])return 0x8876086c;
    memcpy_(scissor,rect,sizeof(scissor));
    return 0;
}
static long STDCALL get_scissor(void *device,int *rect){
    if(!rect)return 0x8876086c;
    memcpy_(rect,scissor,sizeof(scissor));
    return 0;
}
static long STDCALL stretch(void*d,D3DOBJ*src,void*sr,D3DOBJ*dst,void*dr,u32 filter){
    if(graphics&&src&&dst){
        u32 id=target_id(dst),source=target_id(src);
        D3DOBJ *t=id?(D3DOBJ*)id:dst,*from=source?(D3DOBJ*)source:src;
        Stretch msg={id,{t->pad[0],t->pad[1],t->pad[3]},
            {0,0,from->pad[0],from->pad[1]},{0,0,t->pad[0],t->pad[1]},filter};
        if(sr)memcpy_(msg.src,sr,16);
        if(dr)memcpy_(msg.dst,dr,16);
        send_header(BLIT,source,sizeof(msg));send_bytes(&msg,sizeof(msg));
    }
    return 0;
}

static long STDCALL color_fill(void*d,D3DOBJ *dst,int*rect,u32 color){
    u32 id=target_id(dst);
    if(!graphics||!id)return 0;
    D3DOBJ *t=(D3DOBJ*)id;
    Fill f={{t->pad[0],t->pad[1],t->pad[3]},color,{0,0,t->pad[0],t->pad[1]}};
    if(rect)memcpy_(f.rect,rect,16);
    send_header(FILL,id,sizeof(f));send_bytes(&f,sizeof(f));
    return 0;
}
