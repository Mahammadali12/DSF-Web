// Native host for the game's i386 D3D9 frontend.
#define GL_GLEXT_PROTOTYPES
#include <SDL2/SDL.h>
#include <SDL2/SDL_opengl.h>
#include <unistd.h>
#include <cstdio>
#include <cstdlib>
#include <vector>
#include <cstring>
#include <unordered_map>
#include "bridge.h"
using uint32=unsigned;
static SDL_Window *window;
static GLuint program,vbo,ibo,white;
static std::unordered_map<unsigned,GLuint> textures;
static std::unordered_map<unsigned,GLenum> specialTextures;
static int w,h;
static Input input;
/* STAGE-0 measurement: frame timing and draws per frame */
static unsigned drawsThisFrame = 0;
static unsigned long long lastFlipTicks = 0;
static unsigned frameCount = 0;
static unsigned long long totalDraws = 0;
static double totalFrameSec = 0.0;
static const char *vs=R"(#version 330 core
layout(location=0) in vec4 pos;
layout(location=1) in vec2 uv;
layout(location=2) in vec4 col;
uniform mat4 transform;uniform float flipY;
uniform bool mesh;
out vec2 tex;
out vec4 tint;
void main(){
    vec4 p;
    if(mesh){
        p=transform*vec4(pos.xy,0,1);
        p.xy=p.xy*vec2(2,-2)+vec2(-1,1);
    }else{
        p=transform*(pos*vec4(2,-2,0,1)+vec4(-1,1,0,0));
    }
    gl_Position=vec4(p.x,p.y*flipY,0,p.w);
    tex=uv;
    tint=mesh?col:col.bgra;
})";
static const char *fs=R"(#version 330 core
in vec2 tex;
in vec4 tint;
uniform sampler2D image;
uniform vec4 colour,mode;
uniform bool mesh;
uniform float threshold;
out vec4 frag;
void main(){
    if(mesh){
        float op=mode.x;
        frag=op<0.5?tint:op<1.5?tint+colour:op<2.5?tint-colour:op<3.5?tint*colour:op<4.5?(tint+colour)*0.5:colour;
    }else frag=texture(image,tex)*tint;
    if(frag.a<threshold)discard;
})";
static GLuint shader(GLenum type,const char*src){
    GLuint obj=glCreateShader(type);glShaderSource(obj,1,&src,nullptr);glCompileShader(obj);
    int ok;glGetShaderiv(obj,GL_COMPILE_STATUS,&ok);
    if(!ok){char msg[2048];glGetShaderInfoLog(obj,sizeof(msg),0,msg);fprintf(stderr,"%s\n",msg);exit(2);}
    return obj;
}
static void init(){
    if(SDL_Init(SDL_INIT_VIDEO)) {fprintf(stderr,"%s\n",SDL_GetError());exit(2);}
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION,3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION,3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK,SDL_GL_CONTEXT_PROFILE_CORE);
    unsigned flags=SDL_WINDOW_OPENGL|SDL_WINDOW_RESIZABLE;
    if(getenv("DSF_TEST")&&getenv("DSF_HIDDEN"))flags|=SDL_WINDOW_HIDDEN;
    window=SDL_CreateWindow("Driver: San Francisco",SDL_WINDOWPOS_CENTERED,SDL_WINDOWPOS_CENTERED,1280,720,flags);
    if(!window||!SDL_GL_CreateContext(window)){fprintf(stderr,"%s\n",SDL_GetError());exit(2);}
    SDL_GL_GetDrawableSize(window,&w,&h);
    SDL_GL_SetSwapInterval(getenv("DSF_TEST")?0:1);
    fprintf(stderr,"[gl] %s\n",glGetString(GL_RENDERER));
    program=glCreateProgram();
    glAttachShader(program,shader(GL_VERTEX_SHADER,vs));glAttachShader(program,shader(GL_FRAGMENT_SHADER,fs));
    glLinkProgram(program);GLint ok;glGetProgramiv(program,GL_LINK_STATUS,&ok);if(!ok)exit(3);
    glUseProgram(program);
    GLuint vao;glGenVertexArrays(1,&vao);glBindVertexArray(vao);
    glGenBuffers(1,&vbo);glBindBuffer(GL_ARRAY_BUFFER,vbo);
    glGenBuffers(1,&ibo);glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,ibo);
    glGenTextures(1,&white);glBindTexture(GL_TEXTURE_2D,white);
    unsigned pixel=~0u;
    glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA,1,1,0,GL_RGBA,GL_UNSIGNED_BYTE,&pixel);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAX_LEVEL,0);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
    glPixelStorei(GL_UNPACK_ALIGNMENT,1);
    glClearColor(0,0,0,1);glClear(GL_COLOR_BUFFER_BIT);
}
static void upload(Header hd,unsigned char *p){
    if(hd.bytes<sizeof(ImageInfo))return;
    ImageInfo i;memcpy(&i,p,sizeof(i));p+=sizeof(i);
    unsigned n=hd.bytes-sizeof(i);
    GLuint &tex=textures[hd.id];
    if(!tex)glGenTextures(1,&tex);
    glBindTexture(GL_TEXTURE_2D,tex);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAX_LEVEL,0);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_REPEAT);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_REPEAT);
    if(!i.width||!i.height||i.width>16384||i.height>16384)return;
    if((i.format&0xffffff)==0x545844){
        int d=i.format>>24;
        GLenum f=d=='1'?0x83f1:d=='3'?0x83f2:0x83f3;
        unsigned level=0,width=i.width,height=i.height;
        while(n){
            unsigned bytes=((width+3)/4)*((height+3)/4)*(d=='1'?8:16);
            if(bytes>n)return;
            glCompressedTexImage2D(GL_TEXTURE_2D,level++,f,width,height,0,bytes,p);
            n-=bytes;p+=bytes;
            if(width==1&&height==1)break;
            width=width>1?width/2:1;
            height=height>1?height/2:1;
        }
        if(level>1||(level==1&&i.width>=32&&i.height>=32)){
            glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAX_LEVEL,level>1?level-1:14);
            if(level==1)glGenerateMipmap(GL_TEXTURE_2D);
            glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR_MIPMAP_LINEAR);
        }
    }else if(n>=4ull*i.width*i.height){
        glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA,i.width,i.height,0,i.format==32?GL_RGBA:GL_BGRA,GL_UNSIGNED_BYTE,p);
        if(i.format==22)glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_SWIZZLE_A,GL_ONE);
    }else if(n==i.width*i.height){
        glTexImage2D(GL_TEXTURE_2D,0,GL_R8,i.width,i.height,0,GL_RED,GL_UNSIGNED_BYTE,p);
        GLint sw[]={GL_RED,GL_RED,GL_RED,GL_ONE};
        if(i.format==28){sw[0]=sw[1]=sw[2]=GL_ONE;sw[3]=GL_RED;}
        glTexParameteriv(GL_TEXTURE_2D,GL_TEXTURE_SWIZZLE_RGBA,sw);
    }
}
static void upload_dds(Header hd,const unsigned char *p){
    unsigned d[32];
    if(hd.bytes<sizeof(d)||textures.count(hd.id))return;
    memcpy(d,p,sizeof(d));p+=sizeof(d);
    unsigned remaining=hd.bytes-sizeof(d);
    unsigned width=d[4],height=d[3],depth=d[6],levels=d[7]?d[7]:1,format=d[21];
    if(!width||!height||levels>15)return;
    GLenum target;
    if((d[28]&0xfe00)==0xfe00&&width==height&&width<=8192&&
       (format==0x31545844||format==0x33545844||format==0x35545844)){
        target=GL_TEXTURE_CUBE_MAP;
    }else if((d[28]&0x200000)&&format==113&&depth&&width<=256&&height<=256&&depth<=256){
        target=GL_TEXTURE_3D;
    }else return;
    GLuint tex;
    glGenTextures(1,&tex);glBindTexture(target,tex);
    if(target==GL_TEXTURE_CUBE_MAP){
        GLenum f=format==0x31545844?0x83f1:format==0x33545844?0x83f2:0x83f3;
        for(int face=0;face<6;face++){
            unsigned edge=width;
            for(unsigned level=0;level<levels;++level){
                unsigned blocks=(edge+3)/4,bytes=blocks*blocks*(f==0x83f1?8:16);
                if(bytes>remaining){glDeleteTextures(1,&tex);return;}
                glCompressedTexImage2D(GL_TEXTURE_CUBE_MAP_POSITIVE_X+face,level,f,edge,edge,0,bytes,p);
                p+=bytes;remaining-=bytes;edge=std::max(1u,edge/2);
            }
        }
    }else{
        if(remaining<width*height*depth*8){glDeleteTextures(1,&tex);return;}
        glTexImage3D(target,0,GL_RGBA16F,width,height,depth,0,GL_RGBA,GL_HALF_FLOAT,p);
        levels=1;
    }
    glTexParameteri(target,GL_TEXTURE_MAX_LEVEL,levels-1);
    glTexParameteri(target,GL_TEXTURE_MIN_FILTER,levels>1?GL_LINEAR_MIPMAP_LINEAR:GL_LINEAR);
    glTexParameteri(target,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
    for(GLenum axis:{GL_TEXTURE_WRAP_S,GL_TEXTURE_WRAP_T,GL_TEXTURE_WRAP_R})
        glTexParameteri(target,axis,GL_CLAMP_TO_EDGE);
    textures[hd.id]=tex;specialTextures[hd.id]=target;
}
static GLenum blend(unsigned id){
    static GLenum f[]={GL_ONE,GL_ZERO,GL_ONE,GL_SRC_COLOR,GL_ONE_MINUS_SRC_COLOR,GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA,GL_DST_ALPHA,GL_ONE_MINUS_DST_ALPHA,GL_DST_COLOR,GL_ONE_MINUS_DST_COLOR,GL_SRC_ALPHA_SATURATE};
    return id<12?f[id]:GL_ONE;
}
static GLint loc(const char*name){return glGetUniformLocation(program,name);}
#include "pipeline.hpp"
#include "tone.hpp"
static void draw(Header hd,unsigned char*p){
    drawsThisFrame++;
    Pipeline state;
    if(hd.bytes<sizeof(state)+sizeof(Batch))return;
    memcpy(&state,p,sizeof(state));p+=sizeof(state);
    if(state.vc>256||state.pc>256)return;
    unsigned extra=sizeof(state)+(state.vc+state.pc)*16;
    if(hd.bytes<extra+sizeof(Batch))return;
    float *constants=(float*)p;
    p+=extra-sizeof(state);hd.bytes-=extra;
    Batch b;memcpy(&b,p,sizeof(b));p+=sizeof(b);
    uint64_t vertexBytes=uint64_t(b.stride)*b.verts;
    for(auto stride:state.extraStride)vertexBytes+=uint64_t(stride)*b.verts;
    if(sizeof(b)+4+vertexBytes+1ull*b.indices*b.element!=hd.bytes)return;
    set_raster(state);
    if(b.effect==8396&&current&&surfaces.count(hd.id)){
        glColorMask(1,1,1,1);glDisable(GL_STENCIL_TEST);
        resolve_scene(textures.at(hd.id));return;
    }
    set_masks(state);
    if(b.type<1||b.type>6||!b.stride)return;
    glBufferData(GL_ARRAY_BUFFER,vertexBytes,p,GL_STREAM_DRAW);
    for(int i=0;i<16;i++)glDisableVertexAttribArray(i);
    if(b.blend){
        static const GLenum eq[]={GL_FUNC_ADD,GL_FUNC_ADD,GL_FUNC_SUBTRACT,GL_FUNC_REVERSE_SUBTRACT,GL_MIN,GL_MAX};
        glEnable(GL_BLEND);
        // The Shift refraction pass samples the scene in s1 and returns
        // the distorted scene plus highlights. Inheriting additive particle
        // blending adds the scene twice and clips the edges to white.
        bool refraction=b.effect==SHIFT_REFRACTION && surfaces.count(state.textures[1])
                        && b.dst==2 && (b.src==5||b.src==11);
        if(refraction)glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
        else glBlendFunc(blend(b.src),blend(b.dst));
        glBlendEquation(eq[state.blendOp<=5?state.blendOp:1]);
    }else glDisable(GL_BLEND);
    auto prog=programs.find(state.shader);
    if(prog!=programs.end()){
        use_pipeline(prog->second,state,b,constants);
    }else{
        if(b.stride<24)return;
        glDisable(GL_CULL_FACE);glBindSampler(0,0);
        glDisable(GL_DEPTH_TEST);glDepthMask(GL_FALSE);glUseProgram(program);
        glUniform1f(loc("flipY"),current?-1.f:1.f);
        bool mesh=b.mesh&&b.stride==24;
        glUniform1i(loc("mesh"),mesh);
        glUniform1f(loc("threshold"),b.alphaTest?b.alphaRef/255.f:0.f);
        glUniform4fv(loc("colour"),1,b.tint);
        glUniform4fv(loc("mode"),1,b.mode);
        glUniformMatrix4fv(loc("transform"),1,GL_FALSE,b.transform);
        auto it=textures.find(hd.id);
        glBindTexture(GL_TEXTURE_2D,it==textures.end()?white:it->second);
        glEnableVertexAttribArray(0);
        glVertexAttribPointer(0,mesh?2:4,GL_FLOAT,GL_FALSE,b.stride,0);
        if(mesh)glDisableVertexAttribArray(1);
        else {
            glEnableVertexAttribArray(1);
            glVertexAttribPointer(1,2,GL_FLOAT,GL_FALSE,b.stride,(void*)16);
        }
        if(!mesh&&b.stride<28){glDisableVertexAttribArray(2);glVertexAttrib4f(2,1,1,1,1);}
        else {
            glEnableVertexAttribArray(2);
            glVertexAttribPointer(2,4,mesh?GL_FLOAT:GL_UNSIGNED_BYTE,GL_TRUE,b.stride,(void*)(mesh?8ul:24ul));
        }
    }
    static GLenum modes[]={0,GL_POINTS,GL_LINES,GL_LINE_STRIP,GL_TRIANGLES,GL_TRIANGLE_STRIP,GL_TRIANGLE_FAN};
    if(b.indices){
        p+=vertexBytes;
        unsigned first;memcpy(&first,p,4);p+=4;
        glBufferData(GL_ELEMENT_ARRAY_BUFFER,b.indices*b.element,p,GL_STREAM_DRAW);
        glDrawElementsBaseVertex(modes[b.type],b.indices,b.element==4?GL_UNSIGNED_INT:GL_UNSIGNED_SHORT,0,-int(first));
    }else glDrawArrays(modes[b.type],0,b.verts);
}
static void keyboard(SDL_Scancode k,bool down){
    static const unsigned char letters[]={30,48,46,32,18,33,34,35,23,36,37,38,50,49,24,25,16,19,31,20,22,47,17,45,21,44};
    unsigned vk=0,scan=0;
    if(k>=SDL_SCANCODE_A&&k<=SDL_SCANCODE_Z){vk='A'+k-SDL_SCANCODE_A;scan=letters[vk-'A'];}
    else if(k>=SDL_SCANCODE_1&&k<=SDL_SCANCODE_0){scan=2+k-SDL_SCANCODE_1;vk='0'+(scan-1)%10;}
    else if(k>=SDL_SCANCODE_F1&&k<=SDL_SCANCODE_F12){vk=112+k-SDL_SCANCODE_F1;scan=vk<122?vk-53:vk-35;}
    else switch(k){
#define KEY(k,v,s) case SDL_SCANCODE_##k:vk=v;scan=s;break
        KEY(RETURN,13,28);KEY(ESCAPE,27,1);KEY(TAB,9,15);KEY(SPACE,32,57);KEY(BACKSPACE,8,14);
        KEY(LEFT,37,203);KEY(RIGHT,39,205);KEY(UP,38,200);KEY(DOWN,40,208);
        KEY(LSHIFT,16,42);KEY(RSHIFT,16,54);KEY(LCTRL,17,29);KEY(RCTRL,17,157);
        KEY(LALT,18,56);KEY(RALT,18,184);KEY(DELETE,46,211);KEY(HOME,36,199);KEY(END,35,207);
        KEY(PAGEUP,33,201);KEY(PAGEDOWN,34,209);KEY(KP_ENTER,13,156);KEY(GRAVE,192,41);
#undef KEY
        default:return;
    }
    input.vk[vk]=down?scan:0;input.scan[scan]=down?128:0;
}
static void flip(unsigned frame){
    // Optional regression replay, using exactly the SDL input path.
    static const auto replay=[]{
        std::vector<std::pair<unsigned,std::pair<SDL_Scancode,bool>>> events;
        if(const char *script=getenv("DSF_TEST")){
            std::istringstream in(script);
            unsigned start,length;std::string name;
            while(in>>start>>name>>length){
                for(char &c:name)if(c=='_')c=' ';
                auto key=SDL_GetScancodeFromName(name.c_str());
                if(key==SDL_SCANCODE_UNKNOWN){
                    fprintf(stderr,"[test] Unknown key: %s\n",name.c_str());
                    continue;
                }
                events.push_back({start,{key,true}});
                events.push_back({start+length,{key,false}});
            }
        }
        return events;
    }();
    for(auto &event:replay)if(frame==event.first)keyboard(event.second.first,event.second.second);
    if(!replay.empty()&&frame==replay.back().first)SDL_GL_SetSwapInterval(1);
    if(current)set_target(0,{});
    SDL_Event e;
    while(SDL_PollEvent(&e)){
        if(e.type==SDL_QUIT)input.quit=1;
        if(e.type==SDL_KEYDOWN||e.type==SDL_KEYUP)keyboard(e.key.keysym.scancode,e.type==SDL_KEYDOWN);
        if(e.type==SDL_MOUSEMOTION){
            int ww,wh;SDL_GetWindowSize(window,&ww,&wh);
            if(ww>0&&wh>0){
                input.cursor[0]=e.motion.x*1280/ww;
                input.cursor[1]=e.motion.y*720/wh;
            }
            input.motion[0]+=e.motion.xrel;
            input.motion[1]+=e.motion.yrel;
        }
        if(e.type==SDL_MOUSEBUTTONDOWN||e.type==SDL_MOUSEBUTTONUP){
            // SDL orders left, middle, right. DirectInput uses left, right, middle.
            int button=e.button.button;
            if(button==SDL_BUTTON_MIDDLE)button=3;
            else if(button==SDL_BUTTON_RIGHT)button=2;
            if(button>=1&&button<=8)input.buttons[button-1]=e.type==SDL_MOUSEBUTTONDOWN?128:0;
        }
        if(e.type==SDL_MOUSEWHEEL)
            input.motion[2]+=e.wheel.y*(e.wheel.direction==SDL_MOUSEWHEEL_FLIPPED?-120:120);
        if(e.type==SDL_WINDOWEVENT&&e.window.event==SDL_WINDOWEVENT_FOCUS_LOST){
            auto quit=input.quit;input={};input.quit=quit;
        }
    }
    static const unsigned stopCapture=getenv("DSF_CAPTURE_UNTIL")
        ?strtoul(getenv("DSF_CAPTURE_UNTIL"),nullptr,10):~0u;
    static const unsigned captureEvery=getenv("DSF_CAPTURE_EVERY")
        ?strtoul(getenv("DSF_CAPTURE_EVERY"),nullptr,10):300;
    if(getenv("DSF_CAPTURE")&&captureEvery&&frame<=stopCapture&&frame%captureEvery==0&&w>0&&h>0){
        std::vector<unsigned char> rgb(w*h*3);
        glPixelStorei(GL_PACK_ALIGNMENT,1);glReadPixels(0,0,w,h,GL_RGB,GL_UNSIGNED_BYTE,rgb.data());
        char name[512];snprintf(name,sizeof(name),"%s-%u.ppm",getenv("DSF_CAPTURE"),frame);
        if(FILE*f=fopen(name,"wb")){
            fprintf(f,"P6\n%d %d\n255\n",w,h);
            for(int y=h-1;y>=0;y--)fwrite(rgb.data()+y*w*3,1,w*3,f);
            fclose(f);
        }
    }
    /* STAGE-0 measurement */
    {
        unsigned long long now = SDL_GetPerformanceCounter();
        if (lastFlipTicks) {
            double freq = (double)SDL_GetPerformanceFrequency();
            double dt = (double)(now - lastFlipTicks) / freq;
            totalFrameSec += dt;
            frameCount++;
            totalDraws += drawsThisFrame;
            if (frameCount % 60 == 0) {
                fprintf(stderr, "[perf] frame %u: %.2f fps, %.0f draws/frame, %.2f ms/frame (avg %.2f fps, %.0f avg draws/frame)\n",
                    frame, 1.0/dt, (double)drawsThisFrame, dt*1000.0,
                    (double)frameCount/totalFrameSec, (double)totalDraws/frameCount);
            }
        }
        lastFlipTicks = now;
        drawsThisFrame = 0;
    }
    SDL_GL_SwapWindow(window);
    SDL_GL_GetDrawableSize(window,&w,&h);
    glDisable(GL_SCISSOR_TEST);
    glViewport(0,0,w,h);glColorMask(1,1,1,1);
    glClearColor(0,0,0,1);glClear(GL_COLOR_BUFFER_BIT);
    if(write(0,&input,sizeof(input))!=sizeof(input))exit(1);
    memset(input.motion,0,sizeof(input.motion));
}
static bool receive(void *data,size_t size){
    while(size){
        auto n=read(0,data,size);if(n<=0)return false;
        data=(char*)data+n;size-=n;
    }
    return true;
}
int main(){
    init();
    Header hd;
    std::vector<unsigned char> payload;
    while(receive(&hd,sizeof(hd))){
        if(hd.bytes>256u*1024*1024)break;
        payload.resize(hd.bytes);
        if(!receive(payload.data(),hd.bytes))break;

        if(auto err=glGetError()){static int z;if(z++<5)fprintf(stderr,"gl err %x\n",err);}
        
        switch(hd.op){
            case FILL:if(hd.bytes==sizeof(Fill)){
                Fill f;memcpy(&f,payload.data(),sizeof(f));
                RestoreTarget restore;
                unsigned c=f.color;
                set_target(hd.id,f.image);
                glColorMask(1,1,1,1);glEnable(GL_SCISSOR_TEST);
                glScissor(f.rect[0],f.rect[1],f.rect[2]-f.rect[0],f.rect[3]-f.rect[1]);
                glClearColor(((c>>16)&255)/255.f,((c>>8)&255)/255.f,(c&255)/255.f,(c>>24)/255.f);
                glClear(GL_COLOR_BUFFER_BIT);glDisable(GL_SCISSOR_TEST);
            }break;
            case UPLOAD_DDS:upload_dds(hd,payload.data());break;
            case UPLOAD:upload(hd,payload.data());break;
            case DRAW:draw(hd,payload.data());break;
            case FLIP:flip(hd.id);break;
            case PROGRAM:translate(hd,payload.data());break;
            case TARGET:if(hd.bytes==sizeof(ImageInfo))set_target(hd.id,*(ImageInfo*)payload.data());break;
            case DEPTH_TARGET:if(hd.bytes==sizeof(ImageInfo))set_depth(hd.id,*(ImageInfo*)payload.data());break;
            case VIEWPORT:if(hd.bytes==sizeof(Viewport)){
                Viewport v;memcpy(&v,payload.data(),sizeof(v));
                if(current)glViewport(v.x,v.y,v.width,v.height);
                else glViewport(v.x*w/1280,h-(v.y+v.height)*h/720,v.width*w/1280,v.height*h/720);
                glDepthRange(v.minZ,v.maxZ);
            }break;
            case BLIT:if(hd.bytes==sizeof(Stretch)){
                Stretch op;memcpy(&op,payload.data(),sizeof(op));
                blit(hd.id,op);
            }break;
            case CLEAR:if(hd.bytes==sizeof(ClearState)){
                ClearState msg;memcpy(&msg,payload.data(),sizeof(msg));
                glDisable(GL_SCISSOR_TEST);
                unsigned c=hd.id,flags=msg.flags;
                glClearDepth(msg.depth);glClearStencil(msg.stencil);
                glColorMask(1,1,1,1);glStencilMask(~0u);glDepthMask(GL_TRUE);
                glClearColor(((c>>16)&255)/255.f,((c>>8)&255)/255.f,(c&255)/255.f,(c>>24)/255.f);
                glClear((flags&1?GL_COLOR_BUFFER_BIT:0)|(flags&4?GL_STENCIL_BUFFER_BIT:0)|
                        (flags&2?GL_DEPTH_BUFFER_BIT:0));
            }break;
            case RELEASE:release_depth(hd.id);
            if(surfaces.count(hd.id)){
                if(hd.id==current)set_target(0,{});
                auto s=surfaces[hd.id];glDeleteFramebuffers(1,&s.fbo);surfaces.erase(hd.id);
            }
            specialTextures.erase(hd.id);
            if(textures.count(hd.id)){glDeleteTextures(1,&textures[hd.id]);textures.erase(hd.id);}break;
        }
    }
    SDL_Quit();
    return 0;
}
