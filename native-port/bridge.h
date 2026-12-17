/* Fixed-width messages between the i386 PE process and native GL host.
 * Both ends are little-endian. Resource ids are opaque to the host. */
typedef struct { unsigned op,id,bytes; } Header;
enum {UPLOAD=1,DRAW,FLIP,CLEAR,RELEASE,PROGRAM,TARGET,BLIT,FILL,VIEWPORT,UPLOAD_DDS};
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
typedef struct { unsigned vs,ps; } ProgramSize;
typedef struct { unsigned short stream,offset;unsigned char type,method,usage,index; } Attribute;
typedef struct {
    unsigned shader,declCount,textures[16],vc,pc,ztest,zwrite;
    Attribute decl[16];
    unsigned colorMask,stencil[8],cull,zfunc,alphaFunc,blendOp;
    unsigned sampler[16];
} Pipeline;
typedef struct { ImageInfo image; unsigned color; int rect[4]; } Fill;
typedef struct { unsigned flags; float depth; unsigned stencil; } ClearState;
typedef struct { unsigned to; ImageInfo image; int src[4],dst[4]; unsigned filter; } Stretch;
