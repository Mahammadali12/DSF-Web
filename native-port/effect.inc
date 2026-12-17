/* D3DX9 binary effect parameter table, offsets relative to byte eight. */
typedef struct {
    const char *name,*semantic;
    u32 cls,type,rows,columns,elements,annotations,members,flags,bytes;
} ParamDesc;
typedef struct {ParamDesc desc; u8 *value;} Parameter;
typedef struct {u32 **words; u32 count; struct PreShader *pre;} ConstantMap;
typedef struct {D3DOBJ obj; ConstantMap vertex,pixel; u32 count; Parameter *params; u32 length;u32 *vs,*ps;u32 vsBytes,psBytes,sent;} Effect;
static Effect *active_effect;
static Parameter * STDCALL fx_get(Effect *fx,void *parent,u32 i){
    return !parent && i<fx->count?fx->params+i:0;
}
static Parameter * STDCALL fx_name(Effect *fx,void *parent,const char*name){
    if(name&&!parent)for(u32 i=0;i<fx->count;i++)if(!strcmp_(fx->params[i].desc.name,name))return fx->params+i;
    return 0;
}
static long STDCALL fx_info(Effect *fx,Parameter *p,ParamDesc *out){
    if(!p||!out)return 0x8876086c;
    *out=p->desc;return 0;
}
static long STDCALL fx_write(Effect*fx,Parameter*p,const void*data,u32 bytes){
    if(!p||!data)return 0x8876086c;
    if(bytes>p->desc.bytes)bytes=p->desc.bytes;
    memcpy_(p->value,data,bytes);
    return 0;
}
static long STDCALL fx_scalar(Effect*fx,Parameter*p,u32 v){return fx_write(fx,p,&v,4);}
static long STDCALL fx_vector(Effect*fx,Parameter*p,void*v){return fx_write(fx,p,v,16);}
static long STDCALL fx_matrix(Effect*fx,Parameter*p,void*v){return fx_write(fx,p,v,64);}
static long STDCALL fx_floats(Effect*fx,Parameter*p,void*v,u32 n){return fx_write(fx,p,v,n*4);}
static long STDCALL fx_vectors(Effect*fx,Parameter*p,void*v,u32 n){return fx_write(fx,p,v,n*16);}
static long STDCALL fx_matrices(Effect*fx,Parameter*p,void*v,u32 n){return fx_write(fx,p,v,n*64);}
static long STDCALL fx_transpose(Effect*fx,Parameter*p,u32*v){
    u32 m[16];for(int i=0;i<16;i++)m[i]=v[i%4*4+i/4];
    return fx_write(fx,p,m,64);
}
static void fx_parse(Effect *fx,u8*src,u32 size){
    fx->length=size;
    if(size<24||*(u32*)src!=0xfeff0901)return;
    u8 *base=src+8;size-=8;
    u32 off=((u32*)src)[1];
    if(off>size-16)return;
    u32 n=*(u32*)(base+off);
    if(!n||n>512)return;
    off+=16;
    fx->params=xalloc(n*sizeof(Parameter));
    if(!fx->params)return;
    for(u32 i=0;i<n;i++){
        if(off>size-16)return;
        u32 *rec=(u32*)(base+off);
        if(rec[0]>size-28||rec[1]>size-4||rec[3]>512)return;
        off+=16+8*rec[3];
        u32 *d=(u32*)(base+rec[0]);
        if(!d[2]||d[2]>=size-4||d[3]>=size-4)return;
        Parameter *p=fx->params+i;
        u32 rows=d[1]<4?d[6]:1,cols=d[1]<4?d[5]:1;
        if(rows>4||cols>4||d[4]>4096)return;
        u32 bytes=4*rows*cols*(d[4]?d[4]:1);
        if(!bytes||bytes>size-rec[1])return;
        char *name=(char*)base+d[2]+4;
        u32 len=0;while(len<size-d[2]-4&&name[len])len++;
        if(len>=size-d[2]-4)return;
        char *copy=xalloc(len+1);
        memcpy_(copy,name,len+1);
        p->desc=(ParamDesc){copy,0,d[1],d[0],rows,cols,d[4],rec[3],d[1]==5?d[5]:0,rec[2],bytes};
        p->value=xalloc(bytes);
        if(d[1]<4)memcpy_(p->value,base+rec[1],bytes);
        else memset_(p->value,0,bytes);
        fx->count++;
    }
}
/* The bridge translates the first SM3 pass on the graphics host. */
static long STDCALL fx_set(D3DOBJ *fx,u32 t){fx->pad[0]=t;return 0;}
static long STDCALL fx_manager(D3DOBJ *fx,u32 m){fx->pad[1]=m;return 0;}
static long STDCALL fx_next(D3DOBJ *fx,u32 prev,u32 *out){
    if(!out)return 0x80070057;
    *out=prev?0:(u32)fx;
    return prev?0x8876086c:0;
}
static long STDCALL fx_begin(D3DOBJ *fx,u32 *count,u32 flags){
    active_effect=(Effect*)fx;
    if(count)*count=1;
    return 0;
}
static long STDCALL fx_desc(D3DOBJ *fx,u32 *out){
    if(!out)return 0x80070057;
    out[0]=0;out[1]=((Effect*)fx)->count;out[2]=1;out[3]=0;
    return 0;
}
static long STDCALL fx_end(D3DOBJ *fx){return 0;}
static long STDCALL fx_pass(D3DOBJ *fx,u32 pass){return 0;}
static u32 STDCALL fx_current(D3DOBJ *fx){return fx->pad[0];}
static void * STDCALL pass_handle(Effect *fx,u32 tech,u32 ix){return ix?0:fx;}
static long STDCALL pass_desc(Effect *fx,void *pass,u32 *out){
    if(!pass||!out)return 0x8876086c;
    out[0]=(u32)"P0";out[1]=0;out[2]=(u32)fx->vs;out[3]=(u32)fx->ps;
    return fx->vs&&fx->ps?0:0x80004005;
}
static long STDCALL ct_desc(D3DOBJ*o,u32*out){
    u32 *h=(u32*)o->pad[0];
    out[0]=(u32)h+h[1];out[1]=h[2];out[2]=h[3];return 0;
}
static void * STDCALL ct_get(D3DOBJ*o,void*parent,u32 i){
    u32 *h=(u32*)o->pad[0];
    return i<h[3]?(u8*)h+h[4]+20*i:0;
}
static long STDCALL ct_info(D3DOBJ *o,u32 *p,u32 *out,u32 *n){
    if(!p||!out)return 0x8876086c;
    u32 base=o->pad[0];
    u16 *type=(u16*)(base+p[3]);
    out[0]=base+p[0];out[1]=p[1]&65535;out[2]=p[1]>>16;out[3]=p[2]&65535;
    for(u32 i=0;i<6;i++)out[4+i]=type[i];
    out[10]=4*type[2]*type[3]*type[4];out[11]=p[4]?base+p[4]:0;
    if(n)*n=1;
    return 0;
}
static void *ct_vt[]={res_QueryInterface,res_AddRef,res_Release,0,0,ct_desc,ct_info,0,ct_get};
EXPORT(D3DXGetShaderConstantTable,long)(u32*code,void**out){
    if(!out||!code)return 0x8876086c;
    *out=0;
    for(u32 *p=code+1;(*p&65535)==65534;p+=1+(*p>>16)){
        if(p[1]!=0x42415443)continue;
        D3DOBJ *ct=d3d9_new(ct_vt,0x41);
        if(!ct)return 0x8007000e;
        ct->pad[0]=(u32)(p+2);*out=ct;return 0;
    }
    return 0x80004005;
}
static void *fx_methods[79]={
    res_QueryInterface,res_AddRef,res_Release,fx_desc,
    [4]=fx_info,[6]=pass_desc,[14]=pass_handle,[8]=fx_get,[9]=fx_name,[20]=fx_write,
    [22]=fx_scalar,[24]=fx_floats,[26]=fx_scalar,[28]=fx_floats,
    [30]=fx_scalar,[32]=fx_floats,[34]=fx_vector,[36]=fx_vectors,
    [38]=fx_matrix,[40]=fx_matrices,[44]=fx_transpose,[52]=fx_scalar,
    [58]=fx_set,[59]=fx_current,[60]=fx_pass,[61]=fx_next,
    [63]=fx_begin,[64]=fx_pass,[65]=fx_end,[66]=fx_end,[67]=fx_end,
    [69]=fx_end,[70]=fx_end,[71]=fx_manager
};
EXPORT(D3DXCreateEffect,long)(void*d,void*s,u32 sl,void*def,void*inc,u32 fl,void*pool,void**eff,void**pe){
    if(pe)*pe=0;
    if(!eff||!s||!sl)return 0x80070057;
    Effect *fx=xalloc(sizeof(Effect));
    if(!fx)return 0x8007000e;
    memset_(fx,0,sizeof(*fx));
    fx->obj.vt=fx_methods;fx->obj.ref=1;fx->obj.kind=0x40;
    fx_parse(fx,s,sl);
    for(u32 i=3;i+2<sl/4;i++){
        u32 *p=(u32*)s+i;
        if((p[1]&65535)!=65534||!p[-1]||p[-1]>sl-i*4)continue;
        if((*p==0xfffe0300&&!fx->vs)||(*p==0xffff0300&&!fx->ps)){
            u32 *copy=xalloc(p[-1]);memcpy_(copy,p,p[-1]);
            if(*p==0xfffe0300){fx->vs=copy;fx->vsBytes=p[-1];}else{fx->ps=copy;fx->psBytes=p[-1];}
        }
    }
    *eff=fx;
    return *eff?0:0x8007000e;
}
