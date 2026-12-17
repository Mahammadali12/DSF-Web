/* SM3 PRES comments hold a separate input constant table, literal pool
 * and FXLC instructions. Their outputs occupy holes in the shader's CTAB.
 * All operand offsets are in components (not vec4 registers). */
typedef struct PreShader {
    ConstantMap inputs;
    const u32 *program,*literal;
    u32 instructions,literals;
} PreShader;
static const u32 *comment(const u32 *code,u32 count,u32 tag,u32 *words){
    for(u32 i=1;i+1<count&&(code[i]&65535)==65534;){
        u32 n=code[i]>>16;
        if(!n||n>=count-i)return 0;
        if(code[i+1]==tag){*words=n-1;return code+i+2;}
        i+=1+n;
    }
    return 0;
}
static void bind_stage(Effect *fx,u32 *code,u32 bytes,ConstantMap *map){
    map_constants(fx,code,bytes,map);
    u32 n,lc,fc;
    const u32 *pres=comment(code,bytes/4,0x53455250,&n);
    if(!pres)return;
    const u32 *lit=comment(pres,n,0x54494c43,&lc);
    const u32 *p=comment(pres,n,0x434c5846,&fc);
    if(!lit||!lc||lit[0]>(lc-1)/2||!p||!fc)return;
    PreShader pre={.literal=lit+1,.literals=*lit,.instructions=*p,.program=p+1};
    const u32 *end=p+fc;
    ++p;
    u32 count=map->count;
    for(u32 i=0;i<pre.instructions;i++){
        if(end-p<2)return;
        u32 op=p[0]>>16,width=p[0]&65535,argc=p[1];
        p+=2;
        if(!width||width>4||!argc||argc>8||end-p<3*(argc+1))return;
        for(u32 j=0;j<=argc;j++,p+=3){
            u32 bank=p[1],index=p[2],size=bank==1?pre.literals:bank==7?64:1024;
            u32 len=(j==0&&(op&0x8000))||(j==argc&&(op&0x7fff)==0x5000)?1:width;
            if(p[0]||index>=size||size-index<len)return;
            if(j==argc&&bank==4&&count<(index+len+3)/4)count=(index+len+3)/4;
        }
    }
    map_constants(fx,(u32*)pres,n*4,&pre.inputs);
    if(count>map->count){
        u32 **words=xalloc(count*16);
        if(!words)sys_exit(2);
        memset_(words,0,count*16);
        if(map->count)memcpy_(words,map->words,map->count*16);
        map->words=words;map->count=count;
    }
    map->pre=xalloc(sizeof(pre));
    if(!map->pre)sys_exit(2);
    *map->pre=pre;
}
static double pre_floor(double x){
    if(!(x>-2147483647.0&&x<2147483647.0))return x;
    s32 i=(s32)x;
    return i-(x<i);
}
static double pre_exp2(double x){
    if(x<-126)return 0;
    if(x>127)return 3.402823466e38;
    if(x!=x)return x;
    double a=pre_floor(x),b=x-a;
    union {u32 bits;float f;} scale={((u32)((s32)a+127))<<23};
    __asm__("f2xm1":"=t"(b):"0"(b));
    return scale.f*(1+b);
}
static void run_pre(const PreShader *pre,u32 *out){
    const u32 *p=pre->program;
    double temp[64]={0};
    for(u32 i=0;i<pre->instructions;i++){
        u32 op=p[0]>>16,width=p[0]&65535,argc=p[1];
        p+=2;
        double a[8][4]={{0}},result[4]={0};
        for(u32 j=0;j<argc;j++,p+=3)for(u32 k=0;k<width;k++){
            u32 idx=p[2]+((!j&&(op&0x8000))?0:k);
            if(p[1]==1)memcpy_(&a[j][k],pre->literal+idx*2,8);
            if(p[1]==2&&idx<pre->inputs.count*4&&pre->inputs.words[idx]){
                float f;memcpy_(&f,pre->inputs.words[idx],4);a[j][k]=f;
            }
            if(p[1]==7)a[j][k]=temp[idx];
        }
        op&=0x7fff;
        if(op==0x5000){
            for(u32 k=0;k<width;k++)result[0]+=a[0][k]*a[1][k];
            width=1;
        }else if(op==0x70e0){
            for(u32 k=0;k<4;k++)result[0]+=a[k][0]*a[k+4][0];
        }else for(u32 k=0;k<width;k++){
            double x=a[0][k],y=a[1][k],z=a[2][k];
            switch(op){
                case 0x1000:result[k]=x;break;
                case 0x1010:result[k]=-x;break;
                case 0x1030:result[k]=x?1.0/x:0;break;
                case 0x1040:result[k]=x-pre_floor(x);break;
                case 0x1050:result[k]=pre_exp2(x);break;
                case 0x2000:result[k]=x<y?x:y;break;
                case 0x2010:result[k]=x>y?x:y;break;
                case 0x2020:result[k]=x<y;break;
                case 0x2040:result[k]=x+y;break;
                case 0x2050:result[k]=x*y;break;
                case 0x3000:result[k]=x>=0?y:z;break;
                default:return;
            }
        }
        for(u32 k=0;k<width;k++){
            u32 idx=p[2]+k;
            if(p[1]==7)temp[idx]=result[k];
            if(p[1]==4){float f=result[k];memcpy_(out+idx,&f,4);}
        }
        p+=3;
    }
}
