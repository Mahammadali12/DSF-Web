// Resolve the linear scene before the game's 2D overlays. This fallback
// runs in place of the combined bloom, AA and exposure D3DX pass.
static void resolve_scene(GLuint texture){
    static GLuint tone;
    if(!tone){
        const char *vertex=R"(#version 330 core
out vec2 uv;
void main(){
    uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    gl_Position=vec4(2.*uv-1.,0.,1.);
})";
        const char *fragment=R"(#version 330 core
in vec2 uv;
out vec4 frag;
uniform sampler2D scene;
void main(){
    vec3 rgb=clamp(texture(scene,uv).rgb,0.,1000.);
    vec3 color=1.12*rgb/(rgb+1.25);
    frag=vec4(pow(color,vec3(0.68)),1.);
})";
        tone=glCreateProgram();
        GLuint v=shader(GL_VERTEX_SHADER,vertex),f=shader(GL_FRAGMENT_SHADER,fragment);
        glAttachShader(tone,v);glAttachShader(tone,f);glLinkProgram(tone);
        glDeleteShader(v);glDeleteShader(f);
    }
    glUseProgram(tone);
    glDisable(GL_DEPTH_TEST);glDepthMask(GL_FALSE);glDisable(GL_BLEND);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D,texture);
    glDrawArrays(GL_TRIANGLES,0,3);
}
