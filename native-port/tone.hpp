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
float luma(vec3 c){return dot(c,vec3(0.2126,0.7152,0.0722));}
vec3 mapColor(vec2 coord){
    vec3 hdr=clamp(texture(scene,coord).rgb,0.,1000.);
    vec3 base=pow(1.12*hdr/(hdr+1.25),vec3(0.68));
    vec3 v=0.85*hdr;
    vec3 film=(v*(2.51*v+0.03))/(v*(2.43*v+0.59)+0.14);
    vec3 c=mix(base,film,0.42);
    return clamp(mix(vec3(luma(c)),c,1.08),0.,1.);
}
void main(){
    // Filter diagonal stair steps in display space, before the HUD.
    vec2 pixel=1./vec2(textureSize(scene,0));
    vec3 c=mapColor(uv);
    float nw=luma(mapColor(uv+pixel*vec2(-1,-1)));
    float ne=luma(mapColor(uv+pixel*vec2( 1,-1)));
    float sw=luma(mapColor(uv+pixel*vec2(-1, 1)));
    float se=luma(mapColor(uv+pixel*vec2( 1, 1)));
    float lo=min(luma(c),min(min(nw,ne),min(sw,se)));
    float hi=max(luma(c),max(max(nw,ne),max(sw,se)));
    if(hi-lo>max(0.045,hi*0.12)){
        vec2 dir=vec2(sw+se-nw-ne,nw+sw-ne-se);
        float scale=min(abs(dir.x),abs(dir.y))+max(0.008,(nw+ne+sw+se)/32.);
        dir=clamp(dir/scale,-6.,6.)*pixel;
        vec3 inner=0.5*(mapColor(uv-dir/6.)+mapColor(uv+dir/6.));
        vec3 wide=0.5*inner+0.25*(mapColor(uv-dir*0.5)+mapColor(uv+dir*0.5));
        c=mix(c,luma(wide)<lo||luma(wide)>hi?inner:wide,0.8);
    }
    frag=vec4(c,1.);
})";
        tone=glCreateProgram();
        GLuint v=shader(GL_VERTEX_SHADER,vertex),f=shader(GL_FRAGMENT_SHADER,fragment);
        glAttachShader(tone,v);glAttachShader(tone,f);glLinkProgram(tone);
        glDeleteShader(v);glDeleteShader(f);
    }
    glUseProgram(tone);glDisable(GL_CULL_FACE);glBindSampler(0,0);
    glDisable(GL_DEPTH_TEST);glDepthMask(GL_FALSE);glDisable(GL_BLEND);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D,texture);
    glDrawArrays(GL_TRIANGLES,0,3);
}
