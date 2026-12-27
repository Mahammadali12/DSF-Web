// Freestanding worker ABI. The host starts two copies of scene() with
// different lane IDs, then joins them before reading either result.
typedef unsigned U;
#ifdef SOURCE_SINGLE
typedef float Real;
#define ROOT __builtin_sqrtf
#else
typedef double Real;
#define ROOT __builtin_sqrt
#endif
#ifdef _WIN32
int _fltused;
#define FN __declspec(dllexport) __declspec(noinline)
#else
#define FN __attribute__((noinline))
#endif
enum { N=24, W=64, H=48 };
typedef struct { Real x,y,vx,vy,m; } Body;
typedef struct { Body bank[2][N]; U image[W*H]; } Scene;
static Scene scenes[2];

FN void initialize(Scene *s,U seed){
    for(U i=0;i<N;i++){
        seed=1664525u*seed+1013904223u;
        Body *b=s->bank[0]+i;
        b->x=(int)(seed&1023)-512;
        b->y=(int)((seed>>10)&1023)-512;
        b->vx=b->y*(Real)0x1p-9;
        b->vy=b->x*(Real)-0x1p-9;
        b->m=1+(int)((seed>>20)&31);
    }
}
FN void integrate(Body *out,const Body *in){
    for(U i=0;i<N;i++){
        Real ax=0,ay=0;
        for(U j=0;j<N;j++){
            Real dx=in[j].x-in[i].x,dy=in[j].y-in[i].y;
            Real r2=dx*dx+dy*dy+16;
            Real scale=in[j].m/(r2*ROOT(r2));
            ax+=dx*scale;
            ay+=dy*scale;
        }
        out[i].vx=in[i].vx+ax;
        out[i].vy=in[i].vy+ay;
        out[i].x=in[i].x+out[i].vx;
        out[i].y=in[i].y+out[i].vy;
        out[i].m=in[i].m;
    }
}
FN U palette(U x,U k){
    switch(k&7){
    case 0:return x*19+23;
    case 1:return x^(x>>5);
    case 2:return x*31-7;
    case 3:return (x<<7)|(x>>25);
    case 4:return (x*x)^0xa355u;
    case 5:return (x+49u)*37;
    case 6:return (x|0x200u)-(x&31);
    default:return ~x;
    }
}
FN U opaque(U prev,U ink){return ink;}
FN U blend(U prev,U ink){return (prev>>1)+(ink>>1);}
typedef U (*Shader)(U,U);
static Shader const shaders[]={opaque,blend};
FN void raster(U *image,const Body *b,U step){
    for(U i=0;i<W*H;i++)image[i]=0;
    for(U i=0;i<N;i++){
        int cx=(int)(b[i].x*(Real)0x1p-5)+W/2;
        int cy=(int)(b[i].y*(Real)0x1p-5)+H/2;
        int r=2+(int)b[i].m/8;
        U color=palette(i+step*131,step+i);
        Shader shader=shaders[(i+step)&1];
        // Scan-convert the triangle (cx,cy-r),(cx-r,cy+r),(cx+r,cy+r).
        for(int y=-r;y<=r;y++){
            int half=(y+r)/2;
            for(int x=-half;x<=half;x++){
                if((U)(cx+x)>=W || (U)(cy+y)>=H)continue;
                U *p=image+((cy+y)*W+cx+x);
                *p=shader(*p,color+(U)(x+y));
            }
        }
    }
}
static inline U mix(U h,U word){return (h^word)*16777619u;}
FN U checksum(const Body *b,const U *image,U h){
    for(U i=0;i<N;i++){
        // Widen exactly so direct f32 and x87 PC24 hash identical bytes.
        union { double d; U u[2]; } v[4]={{b[i].x},{b[i].y},{b[i].vx},{b[i].vy}};
        for(U j=0;j<4;j++)h=mix(mix(h,v[j].u[0]),v[j].u[1]);
    }
    for(U i=0;i<W*H;i++)h=mix(h,image[i]);
    return h;
}
FN U scene(U lane,U cw,U steps,U seed){
#ifdef _WIN32
    unsigned short word=(unsigned short)cw;
    __asm__ volatile("fninit\n\tfldcw %0"::"m"(word):"memory");
#else
    (void)cw;
#endif
    Scene *s=scenes+lane;
    initialize(s,seed+lane*101);
    U h=2166136261u;
    for(U step=0;step<steps;step++){
        Body *dst=s->bank[(step+1)&1];
        integrate(dst,s->bank[step&1]);
        raster(s->image,dst,step);
        h=checksum(dst,s->image,h);
    }
    return h;
}
