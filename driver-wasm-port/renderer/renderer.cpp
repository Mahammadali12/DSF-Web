// Browser entry points. build.sh generates adapted.cpp from the same sources
// as the native renderer, with GLES substitutions in measure/replay/web.py.
#include <GLES3/gl3.h>
#include <emscripten.h>
#include <vector>
#include <cstring>
#include <cstdint>
#include <algorithm>
#include <unordered_map>
#include "bridge.h"

namespace {
GLuint vao;
bool geometryBound;
struct Geometry {
    const unsigned char *immutable=nullptr;
    GLuint array=0, vertex=0, index=0;
    unsigned mask=0, age=0;
    std::vector<unsigned char> bytes;
    unsigned shader, stride, count, element, declCount;
    Attribute attributes[16];
    unsigned short strides[15];
};
constexpr unsigned slots=16384;
Geometry meshes[slots];
unsigned age;
const unsigned char *wireGeometry;
const unsigned char *immutable;
unsigned mask, *enabled=&mask;

// Sample only to select a slot. Confirm by exact equality before reusing
// any GL buffers. The same bytes can be interpreted by different layouts.
bool bind_geometry(const Pipeline &s,const Batch &b,unsigned char *src,
                   unsigned n,GLuint fallback,GLuint vbo,GLuint ibo){
    auto *p=wireGeometry?wireGeometry:src;
    geometryBound=false;
    if(n>256 && n<=(512u<<10) && s.declCount<=16 && s.shader){
        unsigned hash=n*31+s.shader;
        for(unsigned k=0;k<=6;k++){
            unsigned word;
            memcpy(&word,p+(n-4)*k/6,4);
            hash=(hash^word)*16777619u;
        }
        unsigned base=(hash^(hash>>16))&(slots-4);
        auto *victim=&meshes[base];
        ++age;
        for(unsigned i=base;i<base+4;i++){
            auto &m=meshes[i];
            if(m.age<victim->age)victim=&m;
            if(m.array && m.bytes.size()==n && m.shader==s.shader && m.stride==b.stride &&
               m.count==b.verts && m.element==b.element && m.declCount==s.declCount &&
               !memcmp(m.attributes,s.decl,s.declCount*sizeof(Attribute)) &&
               !memcmp(m.strides,s.extraStride,sizeof m.strides) &&
               ((immutable && immutable==m.immutable) || !memcmp(m.bytes.data(),p,n))){
                m.age=age;
                glBindVertexArray(m.array);
                return geometryBound=true;
            }
        }
        {
            auto &m=*victim;
            m.age=age;
            if(!m.array){
                glGenVertexArrays(1,&m.array);
                glGenBuffers(1,&m.vertex);
                glGenBuffers(1,&m.index);
            }
            glBindVertexArray(m.array);
            glBindBuffer(GL_ARRAY_BUFFER,m.vertex);
            glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,m.index);
            enabled=&m.mask;
            m.bytes.assign(p,p+n);
            m.immutable=immutable;
            if(wireGeometry)memcpy(src,p,n);
            m.shader=s.shader;m.stride=b.stride;m.count=b.verts;m.element=b.element;m.declCount=s.declCount;
            memcpy(m.attributes,s.decl,sizeof m.attributes);
            memcpy(m.strides,s.extraStride,sizeof m.strides);
            return false;
        }
    }
    if(wireGeometry)memcpy(src,p,n);
    enabled=&mask;
    glBindVertexArray(fallback);
    glBindBuffer(GL_ARRAY_BUFFER,vbo);
    return false;
}
void reset_attributes(){
    for(unsigned bits=*enabled;bits;bits&=bits-1)glDisableVertexAttribArray(__builtin_ctz(bits));
    *enabled=0;
}
void enable_attr(unsigned i){*enabled|=1u<<i; glEnableVertexAttribArray(i);}
void disable_attr(unsigned i){*enabled&=~(1u<<i); glDisableVertexAttribArray(i);}
void capability(GLenum e,bool on){
    static signed char caps[65536];
    signed char next=on?1:-1;
    if(caps[e]==next)return;
    caps[e]=next;
    if(on)glEnable(e);else glDisable(e);
}
struct ProgramState {
    std::unordered_map<GLint,GLint> integers;
    std::unordered_map<GLint,GLfloat> floats;
};
static std::unordered_map<GLuint,ProgramState> uniforms;
static ProgramState *active;
void use(GLuint p){
    static GLuint last;
    if(last!=p){glUseProgram(p);last=p;active=&uniforms[p];}
}
template<class Map,class T> bool changed(Map &m,GLint loc,T value){
    if(loc<0)return false;
    auto [i,fresh]=m.try_emplace(loc,value);
    if(!fresh && i->second==value)return false;
    i->second=value;return true;
}
void integer(GLint loc,GLint v){
    if(changed(active->integers,loc,v))glUniform1i(loc,v);
}
void scalar(GLint loc,GLfloat v){
    if(changed(active->floats,loc,v))glUniform1f(loc,v);
}
void depth(GLboolean on){
    static int prev=-1;
    if(prev!=on){prev=on;glDepthMask(on);}
}
void color(GLboolean r,GLboolean g,GLboolean b,GLboolean a){
    static int prev=-1;
    int bits=!!r+2*!!g+4*!!b+8*!!a;
    if(bits!=prev){prev=bits;glColorMask(r,g,b,a);}
}
template<void (*fn)(GLenum)> void setting(GLenum e){
    static GLenum prev=~0u;
    if(e!=prev){prev=e;fn(e);}
}
GLuint unit;
GLuint bindings[16][3];
void activate(GLenum e){
    if(unit!=e-GL_TEXTURE0){unit=e-GL_TEXTURE0;glActiveTexture(e);}
}
void bind_texture(GLenum t,GLuint id){
    auto &bound=bindings[unit][t==GL_TEXTURE_2D?0:t==GL_TEXTURE_3D?1:2];
    if(bound!=id){glBindTexture(t,id);bound=id;}
}
void forget(GLsizei n,const GLuint *ids){
    glDeleteTextures(n,ids);
    memset(bindings,0xff,sizeof bindings);
}
void bind_sampler(GLuint i, GLuint sampler){
    static GLuint last[16];
    if(last[i]!=sampler){glBindSampler(i,sampler);last[i]=sampler;}
}
}
#define glEnableVertexAttribArray enable_attr
#define glDisableVertexAttribArray disable_attr
#define glEnable(e) capability(e,true)
#define glDisable(e) capability(e,false)
#define glUseProgram use
#define glDepthMask depth
#define glColorMask color
#define glDepthFunc setting<glDepthFunc>
#define glCullFace setting<glCullFace>
#define glFrontFace setting<glFrontFace>
#define glBlendEquation setting<glBlendEquation>
#define glUniform1f scalar
#define glUniform1i integer
#define glActiveTexture activate
#define glBindTexture bind_texture
#define glDeleteTextures forget
#define glBindSampler bind_sampler
#include "adapted.cpp"
#include "scale.hpp"

// Trace dictionary entries live for the whole replay and are never modified.
// A hit on the same entry needs neither a CPU copy nor a byte comparison.
void replay_dispatch(Header h,unsigned char *data,const unsigned char *geometry){
    immutable=wireGeometry=geometry;
    dispatch(h,data);
    immutable=wireGeometry=nullptr;
}

// The live transport preserves native packet boundaries. Captured packets
// already have their targets scaled, so only the live input goes through here.
extern "C" EMSCRIPTEN_KEEPALIVE unsigned draws(){
    unsigned result=drawsThisFrame;drawsThisFrame=0;
    return result;
}
extern "C" EMSCRIPTEN_KEEPALIVE int submit(unsigned char *p,unsigned n){
    // Mirror the sender's circular dictionary, including wrap on oversize.
    // References are valid only until their original region is overwritten.
    constexpr unsigned limit=80<<20;
    static std::vector<unsigned char> payload, pool(limit);
    static struct Block { unsigned offset, size, generation; } blocks[32769];
    static unsigned head,generation;
    while(n){
        Header hd;
        if(n<sizeof hd)return -1;
        memcpy(&hd,p,sizeof hd);p+=sizeof hd;n-=sizeof hd;
        if(hd.bytes>n || hd.bytes>(256u<<20) || hd.op<UPLOAD || hd.op>WEB_DRAW)return -2;
        auto bytes=hd.bytes;
        wireGeometry=nullptr;
        if(hd.op==WEB_DRAW){
            if(bytes<4+sizeof(Pipeline)+sizeof(Batch))return -4;
            unsigned tag;memcpy(&tag,p,4);
            unsigned id=tag&0x7fffffff;
            if(!id||id>=32769)return -5;
            auto &block=blocks[id];
            Pipeline state;memcpy(&state,p+4,sizeof state);
            if(state.vc>256||state.pc>256)return -6;
            unsigned cut=4+sizeof state+16*(state.vc+state.pc)+sizeof(Batch);
            if(cut>bytes||bytes-cut>(512u<<10))return -7;
            if(tag>>31){
                unsigned size=bytes-cut;
                if(head+size>limit){head=0;generation++;}
                memcpy(pool.data()+head,p+cut,size);
                block={head,size,generation};
                head+=size;
            }else if(!block.size||cut!=bytes||
              (block.generation!=generation && !(block.generation+1==generation && block.offset>=head)))return -8;
            unsigned size=cut-4+block.size;
            if(payload.size()<size)payload.resize(size);
            memcpy(payload.data(),p+4,cut-4);
            wireGeometry=pool.data()+block.offset;
            hd.op=DRAW;
            hd.bytes=size;
        }else{
            if(payload.size()<bytes)payload.resize(bytes);
            if(bytes)memcpy(payload.data(),p,bytes);
        }
        scale_command(hd,payload.data());
        dispatch(hd,payload.data());
        n-=bytes;p+=bytes;
        if(hd.op==FLIP)return n?-3:int(hd.id);
    }
    return 0;
}
