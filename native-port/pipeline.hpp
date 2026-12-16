#include "sm3.hpp"
struct NativeProgram {
    GLuint id=0;
    std::map<unsigned,unsigned> attributes;
    std::set<unsigned> samplers;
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
        auto frag=f.generate((unsigned*)(p+size.vs),size.ps/4,false);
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
static unsigned current;
static void set_target(unsigned id,ImageInfo info){
    current=id;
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
        glGenFramebuffers(1,&s.fbo);glBindFramebuffer(GL_FRAMEBUFFER,s.fbo);
        glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,t,0);
        glGenRenderbuffers(1,&s.depth);
        glBindRenderbuffer(GL_RENDERBUFFER,s.depth);
        glRenderbufferStorage(GL_RENDERBUFFER,GL_DEPTH24_STENCIL8,s.w,s.h);
        glFramebufferRenderbuffer(GL_FRAMEBUFFER,GL_DEPTH_STENCIL_ATTACHMENT,GL_RENDERBUFFER,s.depth);
    }
    glBindFramebuffer(GL_FRAMEBUFFER,s.fbo);
    glViewport(0,0,s.w,s.h);
}
static void blit(unsigned from,Stretch msg){
    unsigned to=msg.to;
    if(from==to||(from&&!surfaces.count(from)))return;
    if(to&&!surfaces.count(to)){
        unsigned old=current;
        set_target(to,msg.image);
        set_target(old,{});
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
static void attr(const Attribute &d,unsigned location,unsigned stride){
    static const GLenum types[]={GL_FLOAT,GL_FLOAT,GL_FLOAT,GL_FLOAT,GL_UNSIGNED_BYTE,GL_UNSIGNED_BYTE,GL_SHORT,GL_SHORT,GL_UNSIGNED_BYTE,GL_SHORT,GL_SHORT,GL_UNSIGNED_SHORT,GL_UNSIGNED_SHORT,GL_UNSIGNED_INT_2_10_10_10_REV,GL_INT_2_10_10_10_REV,GL_HALF_FLOAT,GL_HALF_FLOAT};
    static const int sizes[]={1,2,3,4,4,4,2,4,4,2,4,2,4,4,4,2,4};
    if(d.stream||d.offset>=stride||d.type>=17||location>=16)return;
    glEnableVertexAttribArray(location);
    glVertexAttribPointer(location,sizes[d.type],types[d.type],d.type==4||(d.type>=8&&d.type<=12)||d.type==14,stride,(void*)(uintptr_t)d.offset);
}
static void use_pipeline(NativeProgram &pr,Pipeline&s,Batch&b,float*constants){
    glUseProgram(pr.id);
    auto uniform=[&](const char*name){return glGetUniformLocation(pr.id,name);};
    glUniform4fv(uniform("vc"),s.vc,constants);
    glUniform4fv(uniform("pc"),s.pc,constants+s.vc*4);
    glUniform1f(uniform("threshold"),b.alphaTest?b.alphaRef/255.f:0.f);
    glUniform1f(uniform("flipY"),current?-1.f:1.f);
    for(unsigned slot:pr.samplers)if(slot<16){
        auto name="s"+std::to_string(slot);
        glUniform1i(uniform(name.c_str()),slot);
        glActiveTexture(GL_TEXTURE0+slot);
        unsigned id=s.textures[slot];
        glBindTexture(GL_TEXTURE_2D,id!=current&&textures.count(id)?textures[id]:white);
    }
    glActiveTexture(GL_TEXTURE0);
    for(unsigned i=0;i<s.declCount&&i<16;i++){
        auto &d=s.decl[i];
        auto it=pr.attributes.find(d.usage|(d.index<<4));
        if(it!=pr.attributes.end())attr(d,it->second,b.stride);
    }
    glDepthMask(s.zwrite);
    if(s.ztest){glEnable(GL_DEPTH_TEST);glDepthFunc(GL_LEQUAL);}else glDisable(GL_DEPTH_TEST);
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
