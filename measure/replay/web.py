"""Adapt an archived native renderer to the browser API in the build directory."""
from pathlib import Path
def section(a,b,new):
    global s
    i=s.index(a)
    s=s[:i]+new+s[s.index(b,i):]
def edit(a,b):
    global s
    assert a in s,a
    s=s.replace(a,b)
def save(name):
    Path(name).write_text(s.replace('#version 330 core','#version 300 es'+('\\n' if name=='sm3.hpp' else '\n')+
        'precision highp float; precision highp int; precision highp sampler2D; precision highp samplerCube; precision highp sampler3D;'))
s=Path('renderer.cpp').read_text()
section('#define GL_GLEXT_PROTOTYPES','#include <unistd.h>', '''#include <GLES3/gl3.h>
#include <emscripten.h>
#include <emscripten/html5.h>
#include <algorithm>
''')
edit('static SDL_Window *window;', '')
section('static void init()', '    program=glCreateProgram()', '''extern "C" EMSCRIPTEN_KEEPALIVE void start(){
    EmscriptenWebGLContextAttributes a;
    emscripten_webgl_init_context_attributes(&a);
    a.alpha=false;a.antialias=false;a.stencil=true;a.majorVersion=2;
    a.preserveDrawingBuffer=true;
    auto ctx=emscripten_webgl_create_context("#canvas",&a);
    if(ctx<=0||emscripten_webgl_make_context_current(ctx)) abort();
    w=960;h=540;
''')
section('        glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA,i.width','\n    }\n}', '''        if(i.format!=32)for(unsigned k=0;k<i.width*i.height;k++){
            std::swap(p[4*k],p[4*k+2]);
            if(i.format==22)p[4*k+3]=255;
        }
        glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,i.width,i.height,0,GL_RGBA,GL_UNSIGNED_BYTE,p);
    }else if(n==i.width*i.height){
        std::vector<unsigned> rgba(n);
        for(unsigned k=0;k<n;k++)rgba[k]=i.format==28?(0xffffffu|(unsigned(p[k])<<24)):(0xff000000u+p[k]*0x10101u);
        glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,i.width,i.height,0,GL_RGBA,GL_UNSIGNED_BYTE,rgba.data());''')
edit('if(level==1)glGenerateMipmap(GL_TEXTURE_2D);','if(level==1)glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAX_LEVEL,0);')
edit('glBufferData(GL_ARRAY_BUFFER,vertexBytes,p,GL_STREAM_DRAW);','''// WebGL2 has no BGRA vertex array format.
    for(unsigned j=0;j<state.declCount&&j<16;++j){
        Attribute d=state.decl[j];
        if(d.type!=4||d.stream>=16)continue;
        unsigned stride=b.stride,base=0;
        for(unsigned k=0;k<d.stream;k++){base+=stride*b.verts;stride=state.extraStride[k];}
        if(d.offset+4<=stride)for(unsigned k=0;k<b.verts;++k){
            auto *v=p+base+k*stride+d.offset;std::swap(v[0],v[2]);
        }
    }
    glBufferData(GL_ARRAY_BUFFER,vertexBytes,p,GL_STREAM_DRAW);''')
edit('glBufferData(GL_ELEMENT_ARRAY_BUFFER,b.indices*b.element,p,GL_STREAM_DRAW);','''if(first)for(unsigned j=0;j<b.indices;++j){
            unsigned val=0;memcpy(&val,p+j*b.element,b.element);val-=first;
            memcpy(p+j*b.element,&val,b.element);
        }
        glBufferData(GL_ELEMENT_ARRAY_BUFFER,b.indices*b.element,p,GL_STREAM_DRAW);''')
edit('glDrawElementsBaseVertex','glDrawElements')
edit(',0,-int(first));',',0);')
section('static void keyboard(', '        switch(hd.op)', '''void dispatch(Header hd,unsigned char *p){
''')
edit('payload.data()', 'p')
edit('flip(hd.id);', 'if(current)set_target(0,{});')
edit('glDepthRange(', 'glDepthRangef(')
edit('glClearDepth(', 'glClearDepthf(')
s=s[:s.index('    SDL_Quit();')]
s=s.rstrip()+'\n'
save('renderer.cpp')
s=Path('pipeline.hpp').read_text()
edit('GLdouble','GLfloat');edit('glGetDoublev','glGetFloatv');edit('glDepthRange(','glDepthRangef(')
edit('GL_CLAMP_TO_BORDER','GL_CLAMP_TO_EDGE')
edit('d.type==4?GL_BGRA:sizes[d.type]','sizes[d.type]')
edit('GL_RGBA,GL_UNSIGNED_BYTE,0);','GL_RGBA,info.format>=111&&info.format<=116?GL_HALF_FLOAT:GL_UNSIGNED_BYTE,0);')
save('pipeline.hpp')
for name in ['tone.hpp','sm3.hpp']:
    s=Path(name).read_text()
    save(name)
s=Path('pipeline.hpp').read_text()
edit('auto uniform=[&](const char*name){return glGetUniformLocation(pr.id,name);};','''static std::unordered_map<unsigned,std::unordered_map<std::string,GLint>> locations;
    auto &table=locations[pr.id];
    auto uniform=[&](const char*name){
        auto [it,fresh]=table.try_emplace(name);
        if(fresh)it->second=glGetUniformLocation(pr.id,name);
        return it->second;
    };''')
save('pipeline.hpp')

# Optional hooks for the live host. Keep the reference replay reproducible.
import sys
if '--live' in sys.argv:
    # The wrapper includes bridge.h before defining its geometry cache.
    s=Path('renderer.cpp').read_text()
    edit('#include "bridge.h"', "")
    edit('GLuint vao;glGenVertexArrays', 'glGenVertexArrays')
    edit('    // WebGL2 has no BGRA', '''    bool resident=bind_geometry(state,b,p,hd.bytes-sizeof(b),vao,vbo,ibo);
    if(!resident){
    // WebGL2 has no BGRA''')
    edit('for(int i=0;i<16;i++)glDisableVertexAttribArray(i);', 'reset_attributes();\n    }')
    edit('unsigned first;memcpy(&first,p,4);p+=4;', 'if(!resident){\n        unsigned first;memcpy(&first,p,4);p+=4;')
    edit('glDrawElements(modes', '}\n        glDrawElements(modes')
    edit('        glEnableVertexAttribArray(0);','        if(!resident){\n        glEnableVertexAttribArray(0);')
    edit('    static GLenum modes[]', '    }\n    static GLenum modes[]')
    edit('if(prog!=programs.end()){', 'if(prog!=programs.end() && linked(prog->second.id)){')
    save('renderer.cpp')
    s=Path('pipeline.hpp').read_text()
    # Let the browser batch compiler work. Query one link status when a
    # program is first needed, retaining the native fallback on failure.
    section('    int ok=0;glGetShaderiv(s,', '    return s;', '')
    section('        GLint ok;glGetProgramiv(prog,', '        programs[h.id]=compiled', '')
    edit('struct Target {', '''static bool linked(GLuint id){
    static std::unordered_map<GLuint,GLint> status;
    auto [it,fresh]=status.try_emplace(id);
    if(fresh){
        glGetProgramiv(id,GL_LINK_STATUS,&it->second);
        if(!it->second){
            char log[1024]={};
            glGetProgramInfoLog(id,sizeof(log),nullptr,log);
            fprintf(stderr,"[sm3] link failed %s\\n",log);
        }
    }
    return it->second;
}
struct Target {''')
    edit('    for(unsigned i=0;i<s.declCount', '    if(!geometryBound)for(unsigned i=0;i<s.declCount')
    save('pipeline.hpp')
