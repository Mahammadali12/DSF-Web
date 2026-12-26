"""Adapt only the benchmark copy to the captured SM3 integer loop opcodes."""
from pathlib import Path
s=Path('driver-wasm-port/runtime/sm3.mjs').read_text()
marker='        if(op===40){'
assert s.count(marker)==1
s=s.replace(marker,"""        if(op===48){
            require(n===5&&type(dst)===7,'DEFI');
            body.push('let iv'+id+' = vec4f('+Array.from(a.subarray(1),x=>(x|0)+'.0').join(',')+');');
            continue;
        }
        if(op===38){
            require(n===1&&type(dst)===7,'REP');depth++;
            const it='loop'+i;
            body.push('for(var '+it+'=0;'+it+'<clamp(i32(iv'+id+'.x),0,128);'+it+'++){');
            continue;
        }
        if(op===39){require(n===0&&depth>0,'ENDREP');depth--;body.push('}');continue}
        if(op===45){
            const opcmp=['','>','==','>=','<','!=','<='][token>>>16&7];
            require(opcmp&&n===2,'BREAKC');
            body.push('if('+src(dst)+'.x '+opcmp+' '+src(a[1])+'.x){break;}');
            continue;
        }
"""+marker)
Path('.bench/web/sm3.mjs').write_text(s)
