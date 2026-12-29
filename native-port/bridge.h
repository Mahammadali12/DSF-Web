/* Fixed-width messages between the i386 PE process and native GL host.
 * Both ends are little-endian. Resource ids are opaque to the host. */
typedef struct { unsigned op,id,bytes; } Header;
enum {UPLOAD=1,DRAW,FLIP,CLEAR,RELEASE,PROGRAM,TARGET,BLIT,FILL,VIEWPORT,UPLOAD_DDS,DEPTH_TARGET,WEB_DRAW};
typedef struct { unsigned width,height,format; } ImageInfo;
typedef struct {
    unsigned type,stride,verts,indices,element,blend,src,dst,alphaTest,alphaRef;
    unsigned effect,mesh;
    float transform[16],tint[4],mode[4];
} Batch;
typedef struct {
    unsigned quit;
    unsigned char vk[256],scan[256];
    int cursor[2],motion[3];
    unsigned char buttons[8];
} Input;
/* Effect lengths identify passes in the supported 1.04 build. */
enum { SHIFT_REFRACTION=12016 };
typedef struct { unsigned vs,ps,effect; } ProgramSize;
typedef struct { unsigned short stream,offset;unsigned char type,method,usage,index; } Attribute;
typedef struct {
    unsigned shader,declCount,textures[16],vc,pc,ztest,zwrite;
    Attribute decl[16];
    unsigned colorMask,stencil[8],cull,zfunc,alphaFunc,blendOp;
    unsigned sampler[16];
    /* Vertex blocks follow Batch in increasing stream order. The first
       uses Batch.stride, the rest use the strides below, zero if absent. */
    unsigned short extraStride[15],reserved;
    unsigned scissor;
    int clip[4];
    float slopeBias,depthBias;
} Pipeline;
typedef struct {unsigned x,y,width,height;float minZ,maxZ;} Viewport;
typedef struct { ImageInfo image; unsigned color; int rect[4]; } Fill;
typedef struct { unsigned flags; float depth; unsigned stencil; } ClearState;
typedef struct { unsigned to; ImageInfo image; int src[4],dst[4]; unsigned filter; } Stretch;
