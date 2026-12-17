// Exercise the real GL context without opening a visible window.
#define main renderer_main
#include "renderer.cpp"
#undef main
#include <cassert>
#include <cmath>

static float depth_at_center(){
    float depth=0;
    glReadPixels(8,8,1,1,GL_DEPTH_COMPONENT,GL_FLOAT,&depth);
    assert(glGetError()==GL_NO_ERROR);
    return depth;
}
static void check_highlights(bool compress,float red,float expected){
    // ps_3_0 mov oC0, c0
    const unsigned code[]={0xffff0300,0x02000001,0x800f0800,0xa0e40000,0xffff};
    auto fragment=sm3::Stage{}.generate(code,5,false,compress);
    GLuint vs=compile_stage(GL_VERTEX_SHADER,R"(#version 330 core
        void main(){
            vec2 uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
            gl_Position=vec4(2.*uv-1.,0.,1.);
        })");
    GLuint ps=compile_stage(GL_FRAGMENT_SHADER,fragment);
    GLuint prog=glCreateProgram();
    glAttachShader(prog,vs);glAttachShader(prog,ps);
    glLinkProgram(prog);
    GLint linked;
    glGetProgramiv(prog,GL_LINK_STATUS,&linked);
    assert(linked);
    glUseProgram(prog);
    glUniform1i(glGetUniformLocation(prog,"alphaFunc"),8);
    glUniform4f(glGetUniformLocation(prog,"pc"),red,red/2,red/4,.25f);
    glDisable(GL_BLEND);glDisable(GL_DEPTH_TEST);
    glDrawArrays(GL_TRIANGLES,0,3);
    float pixel[4];
    glReadPixels(8,8,1,1,GL_RGBA,GL_FLOAT,pixel);
    assert(std::abs(pixel[0]-expected)<.005f);
    assert(std::abs(pixel[1]-expected/2)<.005f);
    assert(std::abs(pixel[2]-expected/4)<.005f);
    assert(std::abs(pixel[3]-.25f)<.005f);
    glUseProgram(0);
    glDeleteShader(vs);glDeleteShader(ps);glDeleteProgram(prog);
}
int main(){
    setenv("DSF_TEST","1",1);
    setenv("DSF_HIDDEN","1",1);
    init();
    ImageInfo color{16,16,21},depth{16,16,75};
    set_target(1,color);
    check_highlights(false,1.f,1.f);
    check_highlights(true,.5f,.5f);
    check_highlights(true,1.f,.8f);
    check_highlights(true,1.8f,.9f);
    set_depth(3,depth);
    glClearDepth(.25);
    glClear(GL_DEPTH_BUFFER_BIT);
    set_target(2,color);
    assert(std::abs(depth_at_center()-.25f)<1e-5f);
    set_depth(4,depth);
    glClearDepth(.75);
    glClear(GL_DEPTH_BUFFER_BIT);
    set_depth(0,{});
    assert(glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE);
    assert(!surfaces.at(2).depth);
    set_depth(3,depth);
    assert(std::abs(depth_at_center()-.25f)<1e-5f);
    set_target(1,color);
    set_depth(4,depth);
    assert(std::abs(depth_at_center()-.75f)<1e-5f);
    release_depth(3);
    assert(!surfaces.at(2).depth);
    release_depth(4);
    assert(!surfaces.at(1).depth&&!activeDepth);
    assert(glGetError()==GL_NO_ERROR);
    glViewport(1,2,10,11);
    glDepthRange(0.25,0.75);
    blit(1,{5,color,{0,0,16,16},{0,0,16,16},1});
    GLint view[4];
    GLdouble limits[2];
    glGetIntegerv(GL_VIEWPORT,view);
    glGetDoublev(GL_DEPTH_RANGE,limits);
    assert(current==1&&view[0]==1&&view[1]==2&&view[2]==10&&view[3]==11);
    assert(limits[0]==0.25&&limits[1]==0.75&&glGetError()==GL_NO_ERROR);

    Pipeline raster{};
    raster.scissor=1;
    raster.clip[0]=2;raster.clip[1]=3;
    raster.clip[2]=8;raster.clip[3]=11;
    raster.depthBias=1.f/16777215.f;
    raster.slopeBias=2.f;
    set_raster(raster);
    GLint box[4];
    glGetIntegerv(GL_SCISSOR_BOX,box);
    assert(glIsEnabled(GL_SCISSOR_TEST)&&box[0]==2&&box[1]==3&&box[2]==6&&box[3]==8);
    GLfloat factor=0,units=0;
    glGetFloatv(GL_POLYGON_OFFSET_FACTOR,&factor);
    glGetFloatv(GL_POLYGON_OFFSET_UNITS,&units);
    assert(glIsEnabled(GL_POLYGON_OFFSET_FILL)&&factor==2.f&&std::abs(units-1.f)<1e-5f);
    set_target(0,{});
    set_raster(raster);
    glGetIntegerv(GL_SCISSOR_BOX,box);
    assert(box[1]==h-11*h/720);
    set_raster({});
    assert(!glIsEnabled(GL_SCISSOR_TEST)&&!glIsEnabled(GL_POLYGON_OFFSET_FILL));

    // Non-contiguous streams occupy consecutive blocks of one VBO.
    Pipeline pipeline{};
    pipeline.extraStride[0]=8;
    pipeline.extraStride[2]=12;
    Batch batch{};
    batch.verts=5;
    batch.stride=16;
    glBufferData(GL_ARRAY_BUFFER,180,nullptr,GL_STREAM_DRAW);
    attr({3,4,1,0,5,1},2,pipeline,batch);
    void *pointer=nullptr;
    glGetVertexAttribPointerv(2,GL_VERTEX_ATTRIB_ARRAY_POINTER,&pointer);
    assert(uintptr_t(pointer)==124);
    GLint stride=0;
    glGetVertexAttribiv(2,GL_VERTEX_ATTRIB_ARRAY_STRIDE,&stride);
    assert(stride==12);
    glDisableVertexAttribArray(2);
    attr({3,8,1,0,5,1},2,pipeline,batch);
    GLint enabled=0;
    glGetVertexAttribiv(2,GL_VERTEX_ATTRIB_ARRAY_ENABLED,&enabled);
    assert(!enabled&&glGetError()==GL_NO_ERROR);
    // The game can supply artist-authored levels instead of a GL downsample.
    struct { ImageInfo info; unsigned char dxt[48]; } packet{{8,8,0x31545844},{}};
    packet.dxt[32]=0xe0;
    packet.dxt[33]=0x07;
    packet.dxt[41]=0xf8;
    upload({UPLOAD,9,sizeof(packet)},reinterpret_cast<unsigned char*>(&packet));
    GLint lastLevel;
    glGetTexParameteriv(GL_TEXTURE_2D,GL_TEXTURE_MAX_LEVEL,&lastLevel);
    assert(lastLevel==2);
    unsigned char sample[8];
    glGetCompressedTexImage(GL_TEXTURE_2D,1,sample);
    assert(sample[0]==0xe0&&sample[1]==0x07);
    glGetCompressedTexImage(GL_TEXTURE_2D,2,sample);
    assert(sample[1]==0xf8&&glGetError()==GL_NO_ERROR);
    SDL_Quit();
    puts("GL depth, clipping, bias, vertex stream and mipmap tests passed");
}
