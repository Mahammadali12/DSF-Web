// Translate the observed D3D9 SM3 instruction stream into typed WGSL.
// Each masked write uses a temporary to preserve aliasing and swizzles.
const components='xyzw';
const type=w=>(w>>>28&7)|(w>>>8&24);
const number=w=>w&2047;
const semantic=w=>(w&31)+'_'+(w>>>16&15);
const require=(ok,reason)=>{if(!ok)throw Error('SM3 '+reason)};
function decode(words,vertex){
    require(words[0]===(vertex?0xfffe0300:0xffff0300),'version');
    const inputs=new Map(),outputs=new Map(),textures=new Map(),locals=new Set(),defs=new Map();
    const body=[],constants=new Set();
    function reg(w){

        const n=number(w),t=type(w);
        if(t===3&&vertex&&n===0){locals.add('addr');return 'addr'}
        if(t===0){locals.add('r'+n);return 'r'+n}
        if(t===1){require(inputs.has(n),'missing input');return 'v'+n}
        if(t===2){
            if(defs.has(n))return 'c'+n;
            require(n<256,'constant range');constants.add(n);
            return (vertex?'vc':'pc')+'['+n+']';
        }
        if(t===(vertex?6:8)){locals.add('o'+n);return 'o'+n}
        throw Error('SM3 register class '+t);
    }
    function src(w,relative){
        const sw=[16,18,20,22].map(i=>components[w>>>i&3]).join('');
        let name=reg(w);
        if(w&8192){
            require(type(w)===2&&vertex&&relative!==undefined&&type(relative)===3,'relative constant');
            name='vc[clamp('+number(w)+' + i32('+reg(relative)+'.'+components[(relative>>>16)&3]+'),0,255)]';
            // The runtime address can select any register up to 255.
            constants.add(255);
        }
        const s=name+'.'+sw,mod=w>>>24&15;
        switch(mod){
            case 0:return s;
            case 1:return '(-'+s+')';
            case 11:return 'abs('+s+')';
            case 12:return '(-abs('+s+'))';
            default:throw Error('SM3 source modifier '+mod);
        }
    }
    let end=false,depth=0;
    for(let i=1;i<words.length;){
        const token=words[i++],op=token&65535;
        if(op===65535){end=true;break}
        const n=op===65534?token>>>16&32767:token>>>24&15;
        require(i+n<=words.length,'truncated operands');
        const a=words.subarray(i,i+n);i+=n;
        if(op===65534||op===0)continue;
        require(!(token&0x50000000),'predicate or co-issue');
        const dst=a[0],id=number(dst);
        if(op===31){
            require(n===2,'DCL');
            const j=number(a[1]),t=type(a[1]);
            if(t===10){
                const dim=dst>>>27&15;
                require(dim>=2&&dim<=4&&j<(vertex?4:16),'sampler');
                textures.set(j,dim);
            }else{
                require(t===1||(vertex&&t===6),'declaration type');
                (t===1?inputs:outputs).set(j,semantic(dst));
            }
            continue;
        }
        if(op===81){
            require(n===5&&type(dst)===2,'DEF');
            defs.set(id,'bitcast<vec4f>(vec4u('+Array.from(a.subarray(1),v=>v+'u').join(',')+'))');
            continue;
        }
        if(op===40){
            require(n===1&&type(dst)===14&&id<16,'IF');
            constants.add(256+(id>>2));depth++;
            body.push('if('+(vertex?'vc':'pc')+'['+(256+(id>>2))+'].'+components[id&3]+' != 0.){');
            continue;
        }
        if(op===41){
            const test=['','>','==','>=','<','!=','<='][token>>>16&7];
            require(test&&n===2,'IFC');depth++;
            body.push('if('+src(dst)+'.x '+test+' '+src(a[1])+'.x){');continue;
        }
        if(op===42||op===43){
            require(n===0&&depth>0,'unmatched conditional');
            if(op===43)depth--;
            body.push(op===42?'} else {':'}');continue;
        }
        if(op===65){
            require(!vertex&&n===1,'TEXKILL');
            body.push('if(any('+reg(dst)+'.xyz < vec3f(0.))){discard;}');continue;
        }
        const arity={1:2,2:3,3:3,4:4,5:3,6:2,7:2,8:3,9:3,10:3,11:3,12:3,13:3,14:2,15:2,
            18:4,19:2,32:3,33:3,35:2,36:2,37:2,46:2,66:3,88:4,90:4,91:2,92:2,95:3};
        require(type(dst)===0||type(dst)===(vertex?6:8)||(vertex&&op===46&&type(dst)===3),'destination');
        const target=reg(dst),operands=[];
        for(let k=1;k<n;k++){
            const w=a[k];
            if(type(w)===10){operands.push(w);continue}
            operands.push(src(w,(w&8192)?a[++k]:undefined));
        }
        require(arity[op]===operands.length+1,'opcode '+op+' or operand count '+n);
        const [x,y,z]=operands;
        let expr;
        switch(op){
            case 1:expr=x;break;
            case 2:expr=x+' + '+y;break;
            case 3:expr=x+' - '+y;break;
            case 4:expr=x+' * '+y+' + '+z;break;
            case 5:expr=x+' * '+y;break;
            case 6:expr='vec4f(1. / '+x+'.x)';break;
            case 7:expr='vec4f(inverseSqrt(abs('+x+'.x)))';break;
            case 8:expr='vec4f(dot('+x+'.xyz,'+y+'.xyz))';break;
            case 9:expr='vec4f(dot('+x+','+y+'))';break;
            case 10:expr='min('+x+','+y+')';break;
            case 11:expr='max('+x+','+y+')';break;
            case 12:expr='select(vec4f(0.),vec4f(1.),'+x+' < '+y+')';break;
            case 13:expr='step('+y+','+x+')';break;
            case 14:expr='vec4f(exp2('+x+'.x))';break;
            case 15:expr='vec4f(log2(abs('+x+'.x)))';break;
            case 18:expr='mix('+z+','+y+','+x+')';break;
            case 19:expr='fract('+x+')';break;
            case 32:expr='vec4f(pow(abs('+x+'.x),'+y+'.x))';break;
            case 33:expr='vec4f(cross('+x+'.xyz,'+y+'.xyz),1.)';break;
            case 35:expr='abs('+x+')';break;
            case 36:expr='vec4f(normalize('+x+'.xyz),1.)';break;
            case 37:expr='vec4f(cos('+x+'.x),sin('+x+'.x),0.,0.)';break;
            case 46:expr='round('+x+')';break;
            case 66:case 95:{
                const j=number(y),mode=token>>>16&255;
                require(mode<=2&&textures.has(j)&&type(y)===10&&(!vertex||op===95),'texture instruction');
                const name=(vertex?'vt':'tex')+j;
                const uv=x+(textures.get(j)===2?'.xy':'.xyz')+(mode===1?' / '+x+'.w':'');
                const method=op===95?'Level':mode===2?'Bias':'';
                const sw=[16,18,20,22].map(k=>components[y>>>k&3]).join('');
                expr='textureSample'+method+'('+name+',s_'+name+','+uv+(method?','+x+'.w':'')+').'+sw;break;
            }
            case 90:expr='vec4f(dot('+x+'.xy,'+y+'.xy) + '+z+'.x)';break;
            case 91:expr='dpdx('+x+')';break;
            case 92:expr='dpdy('+x+')';break;
            case 88:expr='select('+z+','+y+','+x+' >= vec4f(0.))';break;
        }
        require(!(dst&0x0fc00000),'destination modifier');
        if(dst&0x100000)expr='saturate('+expr+')';
        const temp='t'+i;
        body.push('let '+temp+' = '+expr+';');
        for(let j=0;j<4;j++)if(dst&(65536<<j))
            body.push(target+'.'+components[j]+' = '+temp+'.'+components[j]+';');
    }
    require(!depth&&end&&locals.has('o0'),'end or primary output');
    const code=[
        ...Array.from(defs,([j,v])=>'let c'+j+' = '+v+';'),
        ...Array.from(locals,s=>'var '+s+': vec4f;'),...body
    ].join('\n');
    return {inputs,outputs,code,textures,constants};
}

const formats=['float32','float32x2','float32x3','float32x4','unorm8x4','uint8x4','sint16x2','sint16x4',
    'unorm8x4','snorm16x2','snorm16x4','unorm16x2','unorm16x4',null,null,'float16x2','float16x4'];
const dimensions=[1,2,3,4,4,4,2,4,4,2,4,2,4,4,4,2,4];
export function translate(vs,ps,decl,strides,options={}){
    const v=decode(vs,true),p=decode(ps,false),input=[],assign=[],links=[],output=[];
    const buffers=[],streams=[];
    if(typeof strides==='number')strides=[strides];
    for(const [id,key] of v.inputs){
        let off=0;
        for(;off+8<=decl.length;off+=8)if(decl[off+6]+'_'+decl[off+7]===key&&decl[off]!==255)break;
        require(off+8<=decl.length&&decl[off+1]===0&&decl[off+5]===0,'vertex semantic '+key);
        const slot=decl[off],t=decl[off+4],format=formats[t],n=dimensions[t];
        require(format&&strides[slot],'vertex type '+t+' or stream '+slot);
        if(!streams.includes(slot)){
            streams.push(slot);buffers.push({arrayStride:strides[slot],attributes:[]});
        }
        buffers[streams.indexOf(slot)].attributes.push({shaderLocation:id,offset:decl[off+2]+256*decl[off+3],format});
        const base=t===5?'u':t===6||t===7?'i':'f';
        input.push('@location('+id+') a'+id+': '+(n===1?'f32':'vec'+n+base));
        const attr=base==='f'?'a'+id:'vec'+n+'f(a'+id+')';
        const value=n<4?'vec4f('+attr+['',',0.,0.,1.)',',0.,1.)',',1.)'][n]:attr+(t===4?'.bgra':'');
        assign.push('let v'+id+' = '+value+';');
    }
    const position=Array.from(v.outputs).find(([,key])=>key==='0_0');
    require(position,'vertex position');
    for(const [id,key] of p.inputs){
        const src=Array.from(v.outputs).find(([,s])=>s===key);
        require(src,'varying '+key);
        links.push('@location('+id+') v'+id+': vec4f');output.push('o'+src[0]);
    }
    const samplers=[],declarations=[];
    for(const [stage,prefix] of [[p,'tex'],[v,'vt']])for(const [j,dim] of stage.textures){
        const binding=samplers.length*2,name=prefix+j;
        samplers.push({slot:stage===v?257+j:j,dim,binding});
        const kind=({2:'2d',3:'cube',4:'3d'})[dim];
        declarations.push('@group(0) @binding('+binding+') var '+name+': texture_'+kind+'<f32>;',
                          '@group(0) @binding('+(binding+1)+') var s_'+name+': sampler;');
    }
    const test=options.alphaFunc||8;
    const reject=['','true','>=','!=','>','<=','==','<',''][test];
    const alpha=reject?'if('+(test===1?'true':'o0.a '+reject+' '+((options.alphaRef||0)/255).toFixed(8))+'){discard;}':'';
    const vcCount=v.constants.size?Math.max(...v.constants)+1:0;
    const pcCount=p.constants.size?Math.max(...p.constants)+1:0;
    const code=[
        'diagnostic(off, derivative_uniformity);',...declarations,
        vcCount?'@group(0) @binding(40) var<uniform> vc:array<vec4f,'+vcCount+'>;':'',
        pcCount?'@group(0) @binding(41) var<uniform> pc:array<vec4f,'+pcCount+'>;':'',
        'struct Output { @builtin(position) pos: vec4f, '+links.join(',')+' };',
        '@vertex fn vs('+input.join(',')+')->Output {',...assign,v.code,
        'return Output('+['o'+position[0],...output].join(',')+');}',
        '@fragment fn fs(input:Output)->@location(0) vec4f {',
        ...Array.from(p.inputs.keys(),j=>'let v'+j+' = input.v'+j+';'),p.code,alpha,'return o0;}'
    ].join('\n');
    return {code,samplers,buffers,streams,vc:v.constants,pc:p.constants,vcCount,pcCount};
}

// Compile CTAB and FXLC once per effect. Parameter values change between draws.
function comment(w,tag){
    for(let i=1;i<w.length&&(w[i]&65535)===65534;){
        const n=w[i]>>>16&32767;
        require(n>0&&i+n<w.length,'comment length');
        if(w[i+1]===tag)return w.subarray(i+2,i+n+1);
        i+=n+1;
    }
}
function constants(w,params){
    const table=comment(w,0x42415443),moves=[];
    if(table){
        const raw=new Uint8Array(table.buffer,table.byteOffset,table.byteLength);
        const view=new DataView(table.buffer,table.byteOffset,table.byteLength);
        for(let j=0;j<table[3];j++){
            const p=table[4]+20*j;
            if(view.getUint16(p+4,true)!==2)continue;
            const start=view.getUint32(p,true),end=raw.indexOf(0,start);
            require(end>=start,'CTAB name');
            const param=params.get(String.fromCharCode(...raw.subarray(start,end)));
            if(!param)continue;
            const first=view.getUint16(p+6,true),count=view.getUint16(p+8,true);
            const info=view.getUint32(p+12,true),columnMajor=view.getUint16(info,true)===3;
            const rows=view.getUint16(info+4,true),cols=view.getUint16(info+6,true);
            require(first+count<=256&&rows&&cols&&rows<=4&&cols<=4,'CTAB dimensions');
            const data=new Float32Array(param.value.buffer,param.value.byteOffset,param.value.byteLength/4);
            for(let r=0;r<count;r++)for(let c=0;c<(columnMajor?rows:cols);c++){
                const k=columnMajor?Math.floor(r/cols)*rows*cols+c*cols+r%cols:r*cols+c;
                if(k<data.length)moves.push({data,k,dst:4*(first+r)+c});
            }
        }
    }
    const copy=out=>{for(const m of moves)out[m.dst]=m.data[m.k]};
    copy.count=moves.reduce((n,m)=>Math.max(n,1+(m.dst>>>2)),0);
    return copy;
}
export function uniforms(w,params){
    const copy=constants(w,params),pres=comment(w,0x53455250);
    const out=new Float32Array(1040);
    if(!pres)return Object.assign(()=>{copy(out);return out},{count:copy.count});
    const lit=comment(pres,0x54494c43),ops=comment(pres,0x434c5846);
    require(lit&&ops&&lit[0]*2+1<=lit.length,'preshader');
    const view=new DataView(lit.buffer,lit.byteOffset,lit.byteLength);
    const input=new Float32Array(1024),temp=new Float64Array(64),update=constants(pres,params);
    const pool=Float64Array.from({length:lit[0]},(_,i)=>view.getFloat64(4+8*i,true));
    const banks={1:pool,2:input,4:out,5:out.subarray(1024),7:temp},program=[];
    for(let i=0,ptr=1;i<ops[0];i++){
        const token=ops[ptr++],n=ops[ptr++],width=token&65535,op=token>>>16&32767;
        require(width>=1&&width<=4&&n>=1&&n<=8,'FXLC shape');
        const args=[];
        for(let j=0;j<=n;j++){
            const relative=ops[ptr++],id=ops[ptr++],offset=ops[ptr++];
            const bank=banks[id],scalar=(j===0&&!!(token>>>31))||(j===n&&op===0x5000);
            require(!relative&&bank&&offset+(scalar?1:width)<=bank.length,'FXLC address');
            if(j===n)require([4,5,7].includes(id),'FXLC output');
            args.push({bank,offset,scalar});
        }
        const dest=args.pop();
        const fn=({0x1000:x=>x,0x1010:x=>-x,0x1030:x=>1/x,0x1040:x=>x-Math.floor(x),
            0x1050:x=>2**x,0x1060:x=>{x=Math.abs(x);return x?Math.log2(x):0},
            0x1070:x=>{x=Math.abs(x);return x?1/Math.sqrt(x):Infinity},
            0x1080:Math.sin,0x1090:Math.cos,0x10a0:Math.asin,0x10b0:Math.acos,0x10c0:Math.atan,
            0x2000:Math.min,0x2010:Math.max,0x2020:(x,y)=>+(x<y),0x2030:(x,y)=>+(x>=y),
            0x2040:(x,y)=>x+y,0x2050:(x,y)=>x*y,0x2060:Math.atan2,0x2080:()=>0,
            0x3000:(x,y,z)=>x>=0?y:z,0x5000:(x,y)=>x*y,
            0x70e0:(...x)=>x.slice(0,x.length/2).reduce((s,v,i)=>s+v*x[i+x.length/2],0)})[op];
        require(fn,'FXLC opcode '+op);
        program.push({args,dest,fn,width,dot:op===0x5000});
    }
    const result=new Float64Array(4);
    const count=program.reduce((n,{dest,width})=>dest.bank===out?
        Math.max(n,Math.ceil((dest.offset+width)/4)):n,copy.count);
    return Object.assign(()=>{
        copy(out);update(input);temp.fill(0);
        for(const {args,dest,fn,width,dot} of program){
            for(let i=0;i<width;i++)
                result[i]=fn(...args.map(a=>a.bank[a.offset+(a.scalar?0:i)]));
            if(dot){
                let sum=0;
                for(let i=0;i<width;i++)sum+=result[i];
                dest.bank[dest.offset]=sum;
            }else dest.bank.set(result.subarray(0,width),dest.offset);
        }
        return out;
    },{count});
}
