#include "sm3.hpp"
struct NativeProgram {
    GLuint id=0;
    std::map<unsigned,unsigned> attributes;
    std::map<unsigned,unsigned> samplers;
};
static std::unordered_map<unsigned,NativeProgram> programs;
static std::unordered_map<std::string,NativeProgram> compiled;
static GLuint compile_stage(GLenum kind,const std::string &source){
    const char*src=source.c_str();
    GLuint s=glCreateShader(kind);
    glShaderSource(s,1,&src,0);glCompileShader(s);
    int ok=0;glGetShaderiv(s,GL_COMPILE_STATUS,&ok);
    if(!ok){
        char log[1024];glGetShaderInfoLog(s,sizeof(log),nullptr,log);
        glDeleteShader(s);throw std::runtime_error(log);
    }
    return s;
}
static void translate(Header h,unsigned char *p){
    ProgramSize size;
    if(h.bytes<sizeof(size))return;
    memcpy(&size,p,sizeof(size));p+=sizeof(size);
    if(sizeof(size)+size.vs+size.ps!=h.bytes||size.vs%4||size.ps%4)return;
    try {
        sm3::Stage v,f;
        auto vert=v.generate((unsigned*)p,size.vs/4,true);
        auto frag=f.generate((unsigned*)(p+size.vs),size.ps/4,false,size.effect==SHIFT_REFRACTION);
        auto key=vert+frag;
        auto it=compiled.find(key);
        if(it!=compiled.end()){programs[h.id]=it->second;return;}
        GLuint vs=compile_stage(GL_VERTEX_SHADER,vert);
        GLuint ps=compile_stage(GL_FRAGMENT_SHADER,frag);
        GLuint prog=glCreateProgram();
        glAttachShader(prog,vs);glAttachShader(prog,ps);
        glDeleteShader(vs);glDeleteShader(ps);
        glLinkProgram(prog);
        GLint ok;glGetProgramiv(prog,GL_LINK_STATUS,&ok);
        if(!ok){
            char log[1024];glGetProgramInfoLog(prog,sizeof(log),nullptr,log);
            glDeleteProgram(prog);throw std::runtime_error(log);
        }
        programs[h.id]=compiled[key]={prog,v.inputs,f.samplers};
        if(getenv("DSF_CAPTURE"))fprintf(stderr,"[sm3] linked %u + %u bytes (%zu programs)\n",size.vs,size.ps,compiled.size());
    }catch(const std::exception&e){fprintf(stderr,"[sm3] %s\n",e.what());}
}
struct Target {GLuint fbo,depth;int w,h;};
static std::unordered_map<unsigned,Target> surfaces;
static std::unordered_map<unsigned,GLuint> depthBuffers;
static GLuint activeDepth;
static unsigned current;
static void attach_depth(Target &s){
    if(s.depth==activeDepth)return;
    glFramebufferRenderbuffer(GL_FRAMEBUFFER,GL_DEPTH_STENCIL_ATTACHMENT,GL_RENDERBUFFER,activeDepth);
    s.depth=activeDepth;
}
static void set_depth(unsigned id,ImageInfo info){
    if(!id)activeDepth=0;
    else{
        if(!info.width||!info.height||info.width>8192||info.height>8192)return;
        auto &buffer=depthBuffers[id];
        if(!buffer){
            glGenRenderbuffers(1,&buffer);
            glBindRenderbuffer(GL_RENDERBUFFER,buffer);
            glRenderbufferStorage(GL_RENDERBUFFER,GL_DEPTH24_STENCIL8,info.width,info.height);
        }
        activeDepth=buffer;
    }
    if(current)attach_depth(surfaces.at(current));
}
static void release_depth(unsigned id){
    auto it=depthBuffers.find(id);
    if(it==depthBuffers.end())return;
    GLuint buffer=it->second;
    if(activeDepth==buffer)activeDepth=0;
    // GL keeps references on other framebuffers even after deletion.
    for(auto &[key,target]:surfaces)if(target.depth==buffer){
        glBindFramebuffer(GL_FRAMEBUFFER,target.fbo);
        glFramebufferRenderbuffer(GL_FRAMEBUFFER,GL_DEPTH_STENCIL_ATTACHMENT,GL_RENDERBUFFER,0);
        target.depth=0;
    }
    glBindFramebuffer(GL_FRAMEBUFFER,current?surfaces.at(current).fbo:0);
    glDeleteRenderbuffers(1,&buffer);
    depthBuffers.erase(it);
}
static void set_target(unsigned id,ImageInfo info){
    current=id;
    glDepthRange(0.,1.);
    if(!id){
        glBindFramebuffer(GL_FRAMEBUFFER,0);glViewport(0,0,w,h);return;
    }
    auto &s=surfaces[id];
    if(!s.fbo){
        if(info.width>8192||info.height>8192||!info.width||!info.height)return;
        s.w=info.width;s.h=info.height;
        GLuint &t=textures[id];
        if(!t)glGenTextures(1,&t);
        glBindTexture(GL_TEXTURE_2D,t);
        glTexImage2D(GL_TEXTURE_2D,0,info.format>=111&&info.format<=116?GL_RGBA16F:GL_RGBA8,s.w,s.h,0,GL_RGBA,GL_UNSIGNED_BYTE,0);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAX_LEVEL,0);
        glGenFramebuffers(1,&s.fbo);glBindFramebuffer(GL_FRAMEBUFFER,s.fbo);
        glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,t,0);
    }
    glBindFramebuffer(GL_FRAMEBUFFER,s.fbo);
    attach_depth(s);
    glViewport(0,0,s.w,s.h);
}
// Temporary bindings for ColorFill and StretchRect must not reset the
// game's viewport or its depth range.
struct RestoreTarget {
    unsigned id=current;
    GLint rect[4];
    GLdouble range[2];
    RestoreTarget(){
        glGetIntegerv(GL_VIEWPORT,rect);
        glGetDoublev(GL_DEPTH_RANGE,range);
    }
    ~RestoreTarget(){
        set_target(id,{});
        glViewport(rect[0],rect[1],rect[2],rect[3]);
        glDepthRange(range[0],range[1]);
    }
};
static void blit(unsigned from,Stretch msg){
    unsigned to=msg.to;
    if(from==to||(from&&!surfaces.count(from)))return;
    glDisable(GL_SCISSOR_TEST);
    if(to&&!surfaces.count(to)){
        RestoreTarget restore;
        set_target(to,msg.image);
    }
    Target a=from?surfaces[from]:Target{0,0,w,h};
    Target b=to?surfaces[to]:Target{0,0,w,h};
    int *s=msg.src,*d=msg.dst;
    if(!from){s[1]=h-s[1];s[3]=h-s[3];}
    if(!to&&msg.image.width&&msg.image.height){
        for(int k=0;k<4;k+=2){
            d[k]=d[k]*w/int(msg.image.width);
            d[k+1]=h-d[k+1]*h/int(msg.image.height);
        }
    }
    glBindFramebuffer(GL_READ_FRAMEBUFFER,a.fbo);
    glBindFramebuffer(GL_DRAW_FRAMEBUFFER,b.fbo);
    glBlitFramebuffer(s[0],s[1],s[2],s[3],d[0],d[1],d[2],d[3],
                      GL_COLOR_BUFFER_BIT,msg.filter==2?GL_LINEAR:GL_NEAREST);
    glBindFramebuffer(GL_FRAMEBUFFER,current?surfaces[current].fbo:0);
}
static void attr(const Attribute &d,unsigned location,const Pipeline &state,const Batch &batch){
    static const GLenum types[]={GL_FLOAT,GL_FLOAT,GL_FLOAT,GL_FLOAT,GL_UNSIGNED_BYTE,GL_UNSIGNED_BYTE,GL_SHORT,GL_SHORT,GL_UNSIGNED_BYTE,GL_SHORT,GL_SHORT,GL_UNSIGNED_SHORT,GL_UNSIGNED_SHORT,GL_UNSIGNED_INT_2_10_10_10_REV,GL_INT_2_10_10_10_REV,GL_HALF_FLOAT,GL_HALF_FLOAT};
    static const int sizes[]={1,2,3,4,4,4,2,4,4,2,4,2,4,4,4,2,4};
    static const unsigned bytes[]={4,8,12,16,4,4,4,8,4,4,8,4,8,4,4,4,8};
    if(d.stream>=16||d.type>=17||location>=16)return;
    unsigned stride=batch.stride;
    uintptr_t offset=d.offset;
    for(unsigned i=0;i<d.stream;i++){
        offset+=uintptr_t(stride)*batch.verts;
        stride=state.extraStride[i];
    }
    if(d.offset+bytes[d.type]>stride)return;
    glEnableVertexAttribArray(location);
    glVertexAttribPointer(location,d.type==4?GL_BGRA:sizes[d.type],types[d.type],d.type==4||(d.type>=8&&d.type<=12)||d.type==14,stride,(void*)offset);
}
static GLuint sampler_object(unsigned bits){
    if(!bits)return 0;
    static std::unordered_map<unsigned,GLuint> samplers;
    GLuint &obj=samplers[bits];
    if(obj)return obj;
    glGenSamplers(1,&obj);
    static const GLenum mode[]={GL_REPEAT,GL_REPEAT,GL_MIRRORED_REPEAT,GL_CLAMP_TO_EDGE,
                                GL_CLAMP_TO_BORDER,GL_CLAMP_TO_EDGE,GL_REPEAT,GL_REPEAT};
    glSamplerParameteri(obj,GL_TEXTURE_WRAP_S,mode[bits&7]);
    glSamplerParameteri(obj,GL_TEXTURE_WRAP_T,mode[(bits>>3)&7]);
    glSamplerParameteri(obj,GL_TEXTURE_WRAP_R,mode[(bits>>6)&7]);
    const bool point=((bits>>15)&7)==1;
    unsigned mip=(bits>>18)&7;
    GLenum filter=point?GL_NEAREST:GL_LINEAR;
    if(mip==1)filter=point?GL_NEAREST_MIPMAP_NEAREST:GL_LINEAR_MIPMAP_NEAREST;
    if(mip>=2)filter=point?GL_NEAREST_MIPMAP_LINEAR:GL_LINEAR_MIPMAP_LINEAR;
    glSamplerParameteri(obj,GL_TEXTURE_MIN_FILTER,filter);
    glSamplerParameteri(obj,GL_TEXTURE_MAG_FILTER,((bits>>12)&7)==1?GL_NEAREST:GL_LINEAR);
    return obj;
}
static void use_pipeline(NativeProgram &pr,Pipeline&s,Batch&b,float*constants){
    glUseProgram(pr.id);
    auto uniform=[&](const char*name){return glGetUniformLocation(pr.id,name);};
    glUniform4fv(uniform("vc"),s.vc,constants);
    glUniform4fv(uniform("pc"),s.pc,constants+s.vc*4);
    glUniform1f(uniform("threshold"),b.alphaRef/255.f);
    glUniform1i(uniform("alphaFunc"),b.alphaTest?s.alphaFunc:8);
    glUniform1f(uniform("flipY"),current?-1.f:1.f);
    for(auto [slot,dim]:pr.samplers)if(slot<16){
        auto name="s"+std::to_string(slot);
        glUniform1i(uniform(name.c_str()),slot);
        glActiveTexture(GL_TEXTURE0+slot);
        unsigned id=s.textures[slot];
        glBindSampler(slot,sampler_object(s.sampler[slot]));
        GLenum target=dim==3?GL_TEXTURE_CUBE_MAP:dim==4?GL_TEXTURE_3D:GL_TEXTURE_2D;
        GLenum actual=specialTextures.count(id)?specialTextures[id]:GL_TEXTURE_2D;
        GLuint fallback=target==GL_TEXTURE_2D?white:0;
        glBindTexture(target,id!=current&&actual==target&&textures.count(id)?textures[id]:fallback);
    }
    glActiveTexture(GL_TEXTURE0);
    for(unsigned i=0;i<s.declCount&&i<16;i++){
        auto &d=s.decl[i];
        auto it=pr.attributes.find(d.usage|(d.index<<4));
        if(it!=pr.attributes.end())attr(d,it->second,s,b);
    }
    glDepthMask(s.zwrite);
    if(s.ztest){glEnable(GL_DEPTH_TEST);glDepthFunc(s.zfunc>=1&&s.zfunc<=8?GL_NEVER+s.zfunc-1:GL_LEQUAL);}else glDisable(GL_DEPTH_TEST);
    if(s.cull==2||s.cull==3){
        glEnable(GL_CULL_FACE);
        glFrontFace(current?GL_CCW:GL_CW);
        glCullFace(s.cull==3?GL_BACK:GL_FRONT);
    }else glDisable(GL_CULL_FACE);
}

static void set_raster(const Pipeline &p){
    if(p.scissor){
        int x0=p.clip[0],y0=p.clip[1],x1=p.clip[2],y1=p.clip[3];
        // Offscreen targets are stored with D3D row zero at GL y=0.
        // Only the window uses a bottom-left origin and drawable scaling.
        if(!current){
            x0=x0*w/1280;x1=x1*w/1280;
            int bottom=h-y1*h/720;
            y1=h-y0*h/720;y0=bottom;
        }
        glEnable(GL_SCISSOR_TEST);
        glScissor(x0,y0,x1-x0,y1-y0);
    }else glDisable(GL_SCISSOR_TEST);
    if(p.slopeBias!=0||p.depthBias!=0){
        glEnable(GL_POLYGON_OFFSET_FILL);
        glPolygonOffset(p.slopeBias,p.depthBias*16777215.f);
    }else glDisable(GL_POLYGON_OFFSET_FILL);
}
static void set_masks(const Pipeline &p){
    unsigned mask=p.colorMask;
    glColorMask(mask&1,mask&2,mask&4,mask&8);
    const unsigned *st=p.stencil;
    if(!st[0]){glDisable(GL_STENCIL_TEST);return;}
    static const GLenum ops[]={GL_KEEP,GL_KEEP,GL_ZERO,GL_REPLACE,GL_INCR,GL_DECR,GL_INVERT,GL_INCR_WRAP,GL_DECR_WRAP};
    glEnable(GL_STENCIL_TEST);
    glStencilMask(st[7]);
    if(st[4]>=1&&st[4]<=8)glStencilFunc(GL_NEVER+st[4]-1,st[5],st[6]);
    if(st[1]<=8&&st[2]<=8&&st[3]<=8)glStencilOp(ops[st[1]],ops[st[2]],ops[st[3]]);
}
