// Translate D3D9 shader model 3 register instructions into GLSL expressions.
// Each stage has its own constants and register file. DCL semantic/index
// pairs link the two stages independently of physical register numbers.
#pragma once
#include <string>
#include <sstream>
#include <stdexcept>
#include <array>
#include <map>
#include <set>
namespace sm3 {
using std::string;
using std::to_string;
using U=unsigned;
inline U kind(U t){return ((t>>28)&7)|((t>>8)&24);}
inline U num(U t){return t&2047;}
inline string components(U token,bool dest){
    string mask=".";
    for(U j=0;j<4;j++){
        if(!dest)mask+="xyzw"[(token>>(16+2*j))&3];
        else if(token&(65536u<<j))mask+="xyzw"[j];
    }
    return mask=="."||mask==".xyzw"?"":mask;
}
struct Stage {
    bool vertex;
    string prefix;
    std::ostringstream decl,body;
    std::map<U,string> defs;
    std::map<U,U> inputs;
    std::map<U,U> samplers;
    string reg(U t,string index=""){
        U i=num(t);
        string n=to_string(i);
        switch(kind(t)){
            case 0:return "r["+n+"]";
            case 1:return "v["+n+"]";
            case 2:if(index.empty()&&defs.count(i))return defs[i];
                   return prefix+"c["+n+index+"]";
            case 3:return "address";
            case 6:return "o["+n+"]";
            case 7:return "iv["+n+"]";
            case 8:return "result["+n+"]";
            case 9:return "depth";
            case 10:return "s"+n;
            case 14:return "vec4(0.0)";
            case 15:return "loopreg";
            case 17:return i?"vec4(gl_FrontFacing?1.0:-1.0)":"gl_FragCoord";
            default:throw std::runtime_error("register "+to_string(kind(t)));
        }
    }
    string source(const U*&p,const U*end){
        if(p>=end)throw std::runtime_error("missing operand");
        U t=*p++;
        string index;
        if(t&8192){
            if(p>=end)throw std::runtime_error("missing address");
            U a=*p++;
            index="+int("+reg(a)+"."+string(1,"xyzw"[(a>>16)&3])+")";
        }
        string s=reg(t,index);
        if(kind(t)==10)return s;
        s+=components(t,false);
        switch((t>>24)&15){
            case 1:return "(-"+s+")";case 11:return "abs("+s+")";case 12:return "(-abs("+s+"))";
            case 13:return "(vec4(1)-"+s+")";default:return s;
        }
    }
    string test(U token,string a,string b){
        static const char*cmp[]={"==",">","==",">=","<","!=","<=","=="};
        return "("+a+").x"+cmp[(token>>16)&7]+"("+b+").x";
    }
    string generate(const U *code,U n,bool vs,bool compressHighlights=false){
        vertex=vs;prefix=vs?"v":"p";
        decl<<"#version 330 core\nuniform vec4 "<<prefix<<"c[256];\n";
        if(vs)decl<<"uniform float flipY;\n";
        if(!vs)decl<<"out vec4 frag;uniform float threshold;uniform int alphaFunc;\n";
        body<<"void main(){vec4 r[32],v[16],o[16],result[4],iv[16],address,depth,loopreg;\n";
        string finish;
        U loop=0;
        for(U i=1;i<n;){
            U t=code[i++],op=t&65535;
            if(op==65535)break;
            U len=op==65534?t>>16:(t>>24)&15;
            if(len>n-i)throw std::runtime_error("shader length");
            const U*p=code+i,*end=p+len;
            i+=len;
            if(op==65534||op==0)continue;
            if(op==31&&len==2){
                U semantic=(p[0]&15)|((p[0]>>12)&0xf0),k=kind(p[1]),j=num(p[1]);
                string name="link"+to_string(semantic);
                if(k==10){
                    U dim=(p[0]>>27)&15;
                    samplers[j]=dim;
                    decl<<"uniform sampler"<<(dim==3?"Cube":dim==4?"3D":"2D")<<" s"<<j<<";\n";
                }else if(k==1){
                    if(vs){
                        inputs[semantic]=j;name="att"+to_string(j);
                        decl<<"layout(location="<<j<<") ";
                    }
                    decl<<"in vec4 "<<name<<";\n";
                    body<<"v["<<j<<"]="<<name<<";\n";
                }else if(k==6){
                    if(!semantic)finish+="gl_Position=o["+to_string(j)+"];gl_Position.y*=flipY;gl_Position.z=gl_Position.z*2.-gl_Position.w;\n";
                    else {decl<<"out vec4 "<<name<<";\n";finish+=name+"=o["+to_string(j)+"];\n";}
                }
                continue;
            }
            if((op==81||op==48)&&len==5){
                string value="vec4(";
                for(int j=1;j<=4;j++){
                    if(j>1)value+=",";
                    value+=op==81?"uintBitsToFloat("+to_string(p[j])+"u)":to_string(int(p[j]))+".0";
                }
                value+=")";
                if(op==81)defs[num(*p)]=value;
                else body<<reg(*p)<<"="<<value<<";\n";
                continue;
            }
            if(op==42){body<<"}else{\n";continue;}
            if(op==43||op==39||op==29){body<<"}\n";continue;}
            if(op==44){body<<"break;\n";continue;}
            if(op==40||op==41||op==45){
                string a=source(p,end);
                body<<"if("<<(op==40?a+".x!=0.0":test(t,a,source(p,end)))<<")"<<(op==45?"break;":"{")<<"\n";
                continue;
            }
            if(op==38){
                string a=source(p,end),l="l"+to_string(loop++);
                body<<"for(int "<<l<<"=0;"<<l<<"<clamp(int("<<a<<".x),0,128);++"<<l<<"){\n";
                continue;
            }
            if(!len)throw std::runtime_error("empty instruction");
            U dest=*p++;
            if(op==65){body<<"if(any(lessThan("<<reg(dest)<<".xyz,vec3(0))))discard;\n";continue;}
            string a=source(p,end),b,c,x;
            if(p<end)b=source(p,end);
            if(p<end)c=source(p,end);
            switch(op){
                case 1:x=a;break;
                case 2:x=a+"+"+b;break;
                case 3:x=a+"-"+b;break;
                case 4:x=a+"*"+b+"+"+c;break;
                case 5:x=a+"*"+b;break;
                case 6:x="vec4(1./"+a+".x)";break;
                case 7:x="vec4(inversesqrt(abs("+a+".x)))";break;
                case 8:x="vec4(dot("+a+".xyz,"+b+".xyz))";break;
                case 9:x="vec4(dot("+a+","+b+"))";break;
                case 10:x="min("+a+","+b+")";break;
                case 11:x="max("+a+","+b+")";break;
                case 12:x="vec4(lessThan("+a+","+b+"))";break;
                case 13:x="step("+b+","+a+")";break;
                case 14:x="vec4(exp2("+a+".x))";break;
                case 15:x="vec4(log2(abs("+a+".x)))";break;
                case 18:x="mix("+c+","+b+","+a+")";break;
                case 19:x="fract("+a+")";break;
                case 32:x="vec4(pow(abs("+a+".x),"+b+".x))";break;
                case 33:x="vec4(cross("+a+".xyz,"+b+".xyz),1)";break;
                case 35:x="abs("+a+")";break;
                case 36:x="vec4(normalize("+a+".xyz),1)";break;
                case 37:x="vec4(cos("+a+".x),sin("+a+".x),0,0)";break;
                case 46:x="round("+a+")";break;
                case 66:case 95:{
                    const U dim=samplers.at(num(end[-1]));
                    string uv=a+(dim==3||dim==4?".xyz":".xy");
                    if(op==95)x="textureLod("+b+","+uv+","+a+".w)";
                    else if(t&0x10000)x="texture("+b+","+uv+"/"+a+".w)";
                    else if(t&0x20000)x="texture("+b+","+uv+","+a+".w)";
                    else x="texture("+b+","+uv+")";
                    break;
                }
                case 88:x="mix("+c+","+b+",greaterThanEqual("+a+",vec4(0)))";break;
                case 90:x="vec4(dot("+a+".xy,"+b+".xy)+"+c+".x)";break;
                case 91:x="dFdx("+a+")";break;
                case 92:x="dFdy("+a+")";break;
                default:throw std::runtime_error("opcode "+to_string(op));
            }
            if(dest&0x100000)x="clamp("+x+",0.,1.)";
            string mask=components(dest,true);
            body<<reg(dest)<<mask<<"=("<<x<<")"<<mask<<";\n";
        }
        if(!vs)finish=R"(
            frag=result[0];
            if(alphaFunc!=8){
                float a=round(clamp(frag.a,0.,1.)*255.);
                float ref=round(threshold*255.);
                if(alphaFunc==1 || (alphaFunc==2 && a>=ref) || (alphaFunc==3 && a!=ref)
                  || (alphaFunc==4 && a>ref) || (alphaFunc==5 && a<=ref)
                  || (alphaFunc==6 && a==ref) || (alphaFunc==7 && a<ref))discard;
            }
        )";
        // Shift adds bright particles to the already tone-mapped scene.
        // Roll off peaks before the 8-bit target clips individual channels.
        // Scale RGB together to preserve hue and leave coverage unchanged.
        if(!vs&&compressHighlights)finish+=R"(
            const float knee=0.6;
            float peak=max(frag.r,max(frag.g,frag.b));
            if(peak>knee){
                float excess=peak-knee;
                float mapped=knee+excess/(1.+excess/(1.-knee));
                frag.rgb*=mapped/peak;
            }
        )";
        return decl.str()+body.str()+finish+"}\n";
    }
};
}
