"""Lower reachable 32-bit PE basic blocks to typed WebAssembly, ahead of time."""
from image import *
from fusion import LOCALS, regions, emit_region, chain
from status import discard_overwritten, compare_branch
from iced_x86 import OpKind as K, Register as R, RegisterExt as Reg, MemorySizeExt, Mnemonic, FlowControl as F
from collections import deque,Counter
import wasmtime
NAMES={v:k.lower() for k,v in vars(Mnemonic).items() if isinstance(v,int)}
LIMIT=0x40000000
GPR='eax ecx edx ebx esp ebp esi edi'.split()
class Unsupported(Exception):pass

def c(v):return f'(i32.const {v & 0xffffffff})'
def get(r):return f'(global.get ${r})'
def setg(r,v):return f'(global.set ${r} {v})'
def op(k,a,b):return f'(i32.{k} {a} {b})'
def add(a,b):return op('add',a,b)
def mask(v,n):return v if n>=32 else op('and',v,c((1<<n)-1))
def reg(r):
    if R.XMM0<=r<=R.XMM7:return f'x{r-R.XMM0}'
    if R.AL<=r<=R.BH or R.AX<=r<=R.DI or R.EAX<=r<=R.EDI:
        return GPR[Reg.full_register32(r)-R.EAX]
    raise Unsupported('register')
def readreg(r):
    v=get(reg(r))
    if R.AH<=r<=R.BH:v=op('shr_u',v,c(8))
    return mask(v,Reg.size(r)*8)
def addr(i,seg=True):
    a=c(i.memory_displacement)
    if i.memory_base:
        if Reg.size(i.memory_base)!=4:raise Unsupported('address16')
        a=add(a,readreg(i.memory_base))
    if i.memory_index:
        if Reg.size(i.memory_index)!=4:raise Unsupported('address16')
        a=add(a,op('mul',readreg(i.memory_index),c(i.memory_index_scale)))
    if seg and i.segment_prefix==R.FS:a=add(a,get('fs'))
    return a
def size(i,j):
    if i.op_kind(j)==K.REGISTER:return Reg.size(i.op_register(j))*8
    if i.op_kind(j)==K.MEMORY:return MemorySizeExt.size(i.memory_size)*8
    return 32
PAGEMAP=1124073472
def check(i,a,n,write=False):
    mode=2 if write else 1
    page=f'(i32.load8_u offset={PAGEMAP} (i32.shr_u (local.get $m) (i32.const 12)))'
    if n==8:
        fail=f'@@FLUSH@@ (global.set $bad (local.get $m)) (global.set $ip {c(i.ip)}) (global.set $fault (i32.const {mode})) unreachable'
        return f'(block (result i32) (local.set $m {a}) (local.set $page {page}) (if (i32.eqz (i32.and (local.get $page) (i32.const {mode}))) (then {fail})) (local.get $m))'
    # Single-page fast path: only load the end-page byte when the access
    # might cross a page boundary.
    end_page=f'(i32.load8_u offset={PAGEMAP} (i32.shr_u (i32.add (local.get $m) (i32.const {n//8-1})) (i32.const 12)))'
    near=f'(i32.gt_u (i32.and (local.get $m) (i32.const 4095)) (i32.const {4096-n}))'
    fail=f'@@FLUSH@@ (global.set $bad (local.get $m)) (global.set $ip {c(i.ip)}) (global.set $fault (i32.const {mode})) unreachable'
    return f'''(block (result i32)
  (local.set $m {a})
  (local.set $page {page})
  (if {near} (then (local.set $page (i32.and (local.get $page) {end_page}))))
  (if (i32.eqz (i32.and (local.get $page) (i32.const {mode}))) (then {fail}))
  (local.get $m))'''
def load(i,a,n=32):
    k={8:'i32.load8_u',16:'i32.load16_u',32:'i32.load',64:'i64.load',128:'v128.load'}.get(n)
    if not k:raise Unsupported('load width')
    return f'({k} {check(i,a,n)})'
def store(i,a,v,n=32):
    k={8:'i32.store8',16:'i32.store16',32:'i32.store',64:'i64.store',128:'v128.store'}.get(n)
    if not k:raise Unsupported('store width')
    return f'({k} {check(i,a,n,True)} {v})'
def val(i,j):
    k=i.op_kind(j)
    if k==K.REGISTER:return readreg(i.op_register(j))
    if k==K.MEMORY:return load(i,addr(i),size(i,j))
    if K.IMMEDIATE8<=k<=K.IMMEDIATE32TO64:return c(i.immediate(j))
    if k==K.NEAR_BRANCH32:return c(i.near_branch_target)
    raise Unsupported('operand form')
def put(i,v,j=0):
    if i.op_kind(j)==K.MEMORY:return store(i,addr(i),v,size(i,j))
    if i.op_kind(j)!=K.REGISTER:raise Unsupported('destination')
    r=i.op_register(j);g=reg(r);bits=size(i,j)
    if bits<32:
        shift=8 if R.AH<=r<=R.BH else 0
        v=op('or',op('and',get(g),c(~(((1<<bits)-1)<<shift))),op('shl',mask(v,bits),c(shift)))
    return setg(g,v)
def condition(k):
    bit=lambda n:op('and',op('shr_u',get('flags'),c(n)),c(1))
    less=op('xor',bit(7),bit(11))
    tests={'o':bit(11),'b':bit(0),'e':bit(6),'be':op('or',bit(0),bit(6)),
           's':bit(7),'p':bit(2),'l':less,'le':op('or',less,bit(6))}
    if k in tests:return tests[k]
    flip={'no':'o','ae':'b','ne':'e','a':'be','ns':'s','np':'p','ge':'l','g':'le'}
    if k not in flip:raise Unsupported('condition')
    return op('xor',tests[flip[k]],c(1))
A,B,V,D='(local.get $a)','(local.get $b)','(local.get $v)','(local.get $d)'
def local(k,v):return f'(local.set ${k} {v})'
def push(i,v):
    a=op('sub',get('esp'),c(4))
    return store(i,a,v)+setg('esp',a)
def pop(i,n=4):
    return local('d',load(i,get('esp')))+setg('esp',add(get('esp'),c(n)))
def lower(i,flags=True):
    m=NAMES[i.mnemonic];sp=get('esp')
    if i.segment_prefix==R.GS:raise Unsupported('GS')
    if m in ('scasb','scasw','scasd','cmpsb','cmpsw','cmpsd') and K.MEMORY_ESEDI in (i.op0_kind,i.op1_kind):
        bits={'b':8,'w':16,'d':32}[m[-1]]
        dual=m.startswith('cmps')
        step=f'(select {c(-bits//8)} {c(bits//8)} {op("and",get("flags"),c(1024))})'
        src=load(i,get('esi'),bits) if dual else mask(get('eax'),bits)
        body=local('a',src)+local('b',load(i,get('edi'),bits))
        body+=setg('flags',f'(call $alu {get("flags")} {A} {B} {op("sub",A,B)} {c(bits)} {c(2)})')
        body+=setg('edi',add(get('edi'),step))
        if dual:body+=setg('esi',add(get('esi'),step))
        if not (i.has_repne_prefix or i.has_rep_prefix):return body
        again=condition('ne' if i.has_repne_prefix else 'e')
        return f'(block (loop (br_if 1 (i32.eqz {get("ecx")})) {body} {setg("ecx",add(get("ecx"),c(-1)))} (br_if 0 {again})))'
    if m in ('bsf','bsr'):
        value=f'(i32.ctz {A})' if m=='bsf' else f'(i32.sub {c(31)} (i32.clz {A}))'
        zero=op('shl',f'(i32.eqz {A})',c(6))
        return local('a',val(i,1))+setg('flags',op('or',op('and',get('flags'),c(~64)),zero))+f'(if {A} (then {put(i,value)}))'
    if m=='pextrw' and size(i,1)==128:
        return put(i,f'(i16x8.extract_lane_u {i.immediate8&7} {val(i,1)})')
    if m in ('rol','ror'):
        bits=size(i,0)
        if bits not in (8,16,32):raise Unsupported('rotate width')
        k='rotl' if m=='rol' else 'rotr'
        x=A if bits==32 else op('mul',A,c(0xffffffff//((1<<bits)-1)))
        s=local('a',val(i,0))+local('b',mask(val(i,1),5))+local('v',mask(op(k,x,B),bits))
        cf=op('and',V,c(1)) if m=='rol' else op('shr_u',V,c(bits-1))
        of=op('and',op('shr_u',op('xor',A,V),c(bits-1)),c(1))
        f=op('or',op('and',get('flags'),c(~2049)),op('or',cf,op('shl',of,c(11))))
        return s+f'(if {B} (then {put(i,V)} {setg("flags",f)}))'
    if m=='pmovmskb' and size(i,1)==128:return put(i,f'(i8x16.bitmask {val(i,1)})')
    if m=='pinsrw' and size(i,0)==128:return put(i,f'(i16x8.replace_lane {i.immediate8&7} {val(i,0)} {val(i,1)})')
    if m=='cvtdq2pd':
        v=val(i,1) if size(i,1)==128 else f'(i64x2.splat {val(i,1)})'
        return put(i,f'(f64x2.convert_low_i32x4_s {v})')
    if m in ('pmaxsw','pminsw','pminub','pmaxub') and size(i,0)==128:
        lane,sign=('i16x8','s') if m.endswith('w') else ('i8x16','u')
        return put(i,f'({lane}.{m[1:4]}_{sign} {val(i,0)} {val(i,1)})')
    if m=='bswap':return put(i,op('or',op('and',op('rotl',val(i,0),c(8)),c(0x00ff00ff)),op('and',op('rotr',val(i,0),c(8)),c(0xff00ff00))))
    if m in ('shufps','shufpd','pshufd','unpcklps','unpckhps','unpcklpd','unpckhpd',
             'movhlps','movlhps','punpcklbw','punpckhbw','punpcklwd','punpckhwd','punpckldq','punpckhdq','punpcklqdq','punpckhqdq') and size(i,0)==128:
        x,y=val(i,0),val(i,1)
        width=4
        if m in ('shufps','pshufd'):
            lanes=[(i.immediate8>>(j*2))&3 for j in range(4)]
            if m=='pshufd':x=y
            else:lanes[2:]=[v+4 for v in lanes[2:]]
        elif m=='shufpd':
            width=8;lanes=[i.immediate8&1,2+(i.immediate8>>1&1)]
        elif m in ('movhlps','movlhps'):
            width=8;lanes=[3,1] if m=='movhlps' else [0,2]
        else:
            width=8 if m.endswith(('pd','qdq')) else 2 if m.endswith('wd') else 1 if m.endswith('bw') else 4
            half=8//width
            start=half if 'pckh' in m else 0
            lanes=[v for j in range(start,start+half) for v in (j,j+2*half)]
        indices=' '.join(str(width*j+k) for j in lanes for k in range(width))
        return put(i,f'(i8x16.shuffle {indices} {x} {y})')
    if m in ('movlps','movhps'):
        lane=int(m=='movhps')
        if i.op0_kind==K.MEMORY:return put(i,f'(i64x2.extract_lane {lane} {val(i,1)})')
        return put(i,f'(i64x2.replace_lane {lane} {val(i,0)} {val(i,1)})')
    if m in ('minps','maxps','minss','maxss','minsd','maxsd','minpd','maxpd'):
        bits=64 if m.endswith('d') else 32
        k=f'f{bits}x{128//bits}'
        a,b=val(i,0),val(i,1)
        if size(i,1)<128:b=f'(i{bits}x{128//bits}.splat {b})'
        test='lt' if m.startswith('min') else 'gt'
        v=f'(v128.bitselect {a} {b} ({k}.{test} {a} {b}))'
        if m[-2]=='s':v=f'({k}.replace_lane 0 {a} ({k}.extract_lane 0 {v}))'
        return put(i,v)
    if m=='cvtdq2ps':return put(i,f'(f32x4.convert_i32x4_s {val(i,1)})')
    if m in ('cvtps2dq','cvttps2dq') and size(i,0)==128:
        # Round the four lanes as requested by MXCSR. The truncating form
        # ignores MXCSR. Store the operand once so a guest fault precedes
        # any destination change, including when src and dst are identical.
        v=val(i,0)
        code=put(i,val(i,1))
        if m=='cvtps2dq':
            rc=op('and',op('shr_u',get('mxcsr'),c(13)),c(3))
            rounded=v
            for mode,fn in reversed(list(enumerate(('nearest','floor','ceil')))):
                rounded=f'(if (result v128) {op("eq",rc,c(mode))} (then (f32x4.{fn} {v})) (else {rounded}))'
            code+=put(i,rounded)
        # Negative overflow already saturates to INT_MIN. Positive
        # overflow and NaN must also produce x86 integer indefinite.
        valid=f'(f32x4.lt {v} (v128.const f32x4 2147483648 2147483648 2147483648 2147483648))'
        invalid='(i32x4.splat (i32.const -2147483648))'
        return code+put(i,f'(v128.bitselect (i32x4.trunc_sat_f32x4_s {v}) {invalid} {valid})')
    if m=='packssdw' and size(i,0)==128:
        return put(i,f'(i16x8.narrow_i32x4_s {val(i,0)} {val(i,1)})')
    if m=='sqrtps':return put(i,f'(f32x4.sqrt {val(i,1)})')
    if m=='pushfd':return push(i,op('and',get('flags'),c(~0x30000)))
    if m=='popfd':
        return pop(i)+setg('flags',op('or',op('and',D,c(0x240dd5)),c(0x202)))
    if m=='cpuid':
        # Fixed single-core, i686-like feature contract up to SSE2.
        def leaf(a,b,x,d):
            return ''.join(setg(g,c(k)) for g,k in zip(['eax','ebx','ecx','edx'],[a,b,x,d]))
        return f'''(if (i32.eqz {get('eax')})
            (then {leaf(1,0x756e6547,0x6c65746e,0x49656e69)})
            (else (if {op("eq",get("eax"),c(1))}
                (then {leaf(0x6b1,0x10000,0,0x07808101)})
                (else {leaf(0,0,0,0)}))))'''
    if m=='mov' and i.op1_kind==K.REGISTER and R.ES<=i.op1_register<=R.GS:
        return put(i,c({R.CS:0x1b,R.DS:0x23,R.SS:0x23,R.ES:0x23,R.FS:0x3b,R.GS:0}[i.op1_register]))
    if m=='xlatb':
        if i.memory_base!=R.EBX:raise Unsupported('xlat address size')
        a=add(get('ebx'),readreg(R.AL))
        if i.segment_prefix==R.FS:a=add(get('fs'),a)
        return setg('eax',op('or',op('and',get('eax'),c(~255)),load(i,a,8)))
    if m=='fxam':return '(call $fxam)'
    if m.startswith('f'):
        at=c(i.ip)
        def st(n=0):return f'(call $st {c(n)} {at})'
        def fp(j):
            if i.op_kind(j)==K.REGISTER:
                if not R.ST0<=i.op_register(j)<=R.ST7:raise Unsupported('x87 reg')
                return st(i.op_register(j)-R.ST0)
            w=size(i,j)
            if w==80:
                a=addr(i)
                p=check(i,a,64)
                return f'(call $ld80 (i64.load {p}) (i32.load16_u {check(i,add(a,c(8)),16)}))'
            if w not in (16,32,64):raise Unsupported('fp width')
            v=val(i,j)
            if m.startswith('fi'):
                if w==16:v=f'(i32.extend16_s {v})'
                return f'(f64.convert_i{max(32,w)}_s {v})'
            if w==64:return f'(f64.reinterpret_i64 {v})'
            if w==32:return f'(f64.promote_f32 (f32.reinterpret_i32 {v}))'
            raise Unsupported('floating width')
        def write(n,v):return f'(call $fpSet {c(n)} {v} {at})'
        drop=f'(call $fpPop {at})'
        if m in ('fptan','fsin','fcos'):
            k='tan' if m=='fptan' else m[1:]
            body=write(0,f'(call ${k} {st()})')
            if m=='fptan':body+=f'(call $fpPush (f64.const 1) {at})'
            clear=setg('sw',op('and',get('sw'),c(~1024)))
            error=setg('sw',op('or',get('sw'),c(1024)))
            return f'(if (f64.ge (f64.abs {st()}) (f64.const 0x1p63)) (then {error}) (else {clear} {body}))'
        if m=='fpatan':return write(1,f'(call $atan2 {st(1)} {st()})')+drop
        if m in ('fld','fild','fld1','fldz','fldpi'):
            v={'fldz':'(f64.const 0)','fld1':'(f64.const 1)','fldpi':'(f64.const 3.141592653589793)'}.get(m) or fp(0)
            return f'(call $fpPush {v} {at})'
        if m in ('fst','fstp','fist','fistp','fisttp'):
            v=st()
            if i.op0_kind==K.REGISTER:s=write(i.op0_register-R.ST0,v)
            else:
                w=size(i,0)
                if m.startswith('fi') and w in (32,64):
                    if m!='fisttp':v=f'(call $fpRound {v})'
                    v=f'(i{w}.trunc_f64_s {v})'
                elif w==32:v=f'(i32.reinterpret_f32 (f32.demote_f64 {v}))'
                elif w==64:v=f'(i64.reinterpret_f64 {v})'
                elif w==80 and m=='fstp':
                    return f'(call $store80 {check(i,addr(i),80,True)} {v})'+drop
                else:raise Unsupported('fp store width')
                s=put(i,v)
            return s+(drop if m.endswith('p') else '')
        if m=='fprem':return write(0,f'(call $fprem {st()} {st(1)})')
        if m=='f2xm1':return write(0,f'(call $f2xm1 {st()})')
        if m=='fyl2x':
            return write(1,f'(f64.mul {st(1)} (call $log2 {st()}))')+drop
        if m=='fscale':
            return write(0,f'(f64.mul {st()} (call $pow2 {st(1)}))')
        if m in ('fabs','fchs','fsqrt','frndint'):
            k={'fabs':'f64.abs','fchs':'f64.neg','fsqrt':'f64.sqrt','frndint':'call $fpRound'}[m]
            return write(0,f'({k} {st()})')
        if m=='fxch':
            n=i.op_register(i.op_count-1)-R.ST0 if i.op_count else 1
            return f'(local.set $wide (i64.reinterpret_f64 {st()}))'+write(0,st(n))+write(n,'(f64.reinterpret_i64 (local.get $wide))')
        if m in ('fcom','fcomp','fcompp','fucom','fucomp','fucompp','fcomi','fcomip','fucomi','fucomip','ftst'):
            rhs='(f64.const 0)' if m=='ftst' else fp(i.op_count-1) if i.op_count else st(1)
            bits=f'(call $fpCompare {st()} {rhs})'
            if 'i' in m:s=setg('flags',op('or',op('and',get('flags'),c(~0x8d5)),bits))
            else:s=setg('sw',op('or',op('and',get('sw'),c(~0x4700)),op('shl',bits,c(8))))
            return s+drop*(2 if m.endswith('pp') else int(m.endswith('p')))
        match=re.fullmatch(r'fi?(add|mul|sub|div)(r?)(p?)',m)
        if match:
            n=i.op0_register-R.ST0 if i.op_count==2 else 0
            x,y=st(n),fp(i.op_count-1)
            if match[2]:x,y=y,x
            v=f'(f64.{match[1]} {x} {y})'
            v=f'(select (f64.promote_f32 (f32.demote_f64 {v})) {v} (i32.eqz {op("and",get("cw"),c(768))}))'
            return write(n,v)+(drop if match[3] else '')
    if m in ('fldl2e','fldln2','fldlg2','fldl2t'):
        import math
        v={'fldl2e':math.log2(math.e),'fldln2':math.log(2),'fldlg2':math.log10(2),'fldl2t':math.log2(10)}[m]
        return f'(call $fpPush (f64.const {v}) {c(i.ip)})'
    if m in ('ucomiss','comiss','ucomisd','comisd','cvttss2si','cvttsd2si','cvtss2si','cvtsd2si'):
        def real(j):
            bits=64 if 'sd' in m else 32
            v=val(i,j)
            v=f'(f{bits}.reinterpret_i{bits} {v})' if i.op_kind(j)==K.MEMORY else f'(f{bits}x{128//bits}.extract_lane 0 {v})'
            return v if bits==64 else f'(f64.promote_f32 {v})'
        if m.startswith('cvt'):
            mode=c(3) if m.startswith('cvtt') else op('and',op('shr_u',get('mxcsr'),c(13)),c(3))
            return put(i,f'(call $scalarInt {real(1)} {mode})')
        return setg('flags',op('or',op('and',get('flags'),c(~0x8d5)),f'(call $fpCompare {real(0)} {real(1)})'))
    if m in ('cvtsi2ss','cvtsi2sd'):
        bits=32 if m.endswith('ss') else 64
        return put(i,f'(f{bits}x{128//bits}.replace_lane 0 {val(i,0)} (f{bits}.convert_i32_s {val(i,1)}))')
    if m in ('movq','movd') and 128 in (size(i,0),size(i,1)):
        k='i64x2' if m=='movq' else 'i32x4'
        v=val(i,1)
        if size(i,1)==128:v=f'({k}.extract_lane 0 {v})'
        if size(i,0)==128:v=f'({k}.replace_lane 0 (v128.const i32x4 0 0 0 0) {v})'
        return put(i,v)
    if m in ('bt','bts','btr','btc') and size(i,0)==32:
        p=addr(i)
        if i.op0_kind==K.MEMORY and i.op1_kind==K.REGISTER:
            p=add(p,op('shl',op('shr_s',val(i,1),c(5)),c(2)))
        s=local('a',load(i,p) if i.op0_kind==K.MEMORY else val(i,0))+local('b',op('shl',c(1),val(i,1)))
        if m!='bt':
            v=op({'bts':'or','btr':'and','btc':'xor'}[m],A,B if m!='btr' else op('xor',B,c(-1)))
            s+=store(i,p,v) if i.op0_kind==K.MEMORY else put(i,v)
        return s+setg('flags',op('or',op('and',get('flags'),c(-2)),op('ne',op('and',A,B),c(0))))
    if m=='lahf':
        return setg('eax',op('or',op('and',get('eax'),c(~0xff00)),op('shl',op('and',get('flags'),c(0xd7)),c(8))))
    if m=='sahf':
        return setg('flags',op('or',op('and',get('flags'),c(~0xd5)),op('and',op('shr_u',get('eax'),c(8)),c(0xd5))))
    if m=="psrad" and size(i,0)==128 and i.op1_kind==K.IMMEDIATE8:
        return put(i,f"(i32x4.shr_s {val(i,0)} {c(min(i.immediate8,31))})")
    if m in ('psrlq','psllq','psrld','pslld') and size(i,0)==128 and i.op1_kind==K.IMMEDIATE8:
        bits=64 if m.endswith('q') else 32
        operation='shr_u' if m[2]=='r' else 'shl'
        return put(i,f'(i{bits}x{128//bits}.{operation} {val(i,0)} {val(i,1)})' if i.immediate8<bits else '(v128.const i32x4 0 0 0 0)')
    if m in ('psrlq','psllq','psrld','pslld','psrad') and size(i,0)==128:
        opcode={'psrlq':0,'psllq':1,'psrld':2,'pslld':3,'psrad':4}[m]
        return put(i,f'(call $vshift {val(i,0)} (i64x2.extract_lane 0 {val(i,1)}) {c(opcode)})')
    if m in ('rcr','rcl') and size(i,0)==32 and i.op1_kind==K.IMMEDIATE8 and i.immediate8==1:
        s=local('a',val(i,0))+local('b',op('and',get('flags'),c(1)))
        if m=='rcr':
            v=op('or',op('shr_u',A,c(1)),op('shl',B,c(31)))
            cf=op('and',A,c(1))
        else:
            v=op('or',op('shl',A,c(1)),B)
            cf=op('shr_u',A,c(31))
        of=op('shl',op('shr_u',op('xor',A,V),c(31)),c(11))
        return s+local('v',v)+put(i,V)+setg('flags',op('or',op('and',get('flags'),c(~2049)),op('or',cf,of)))
    if m in ('nop','endbr32'):return ''
    if m=='lea':return put(i,addr(i,False))
    if m in ('mov','movzx','movsx'):
        v=val(i,1)
        if m=='movsx':v=f'(i32.extend{size(i,1)}_s {v})'
        return put(i,v)
    if m=='push' and size(i,0)==32 and i.op0_kind!=K.IMMEDIATE16:return push(i,val(i,0))
    if m=='pop' and i.op0_kind==K.REGISTER and size(i,0)==32:return pop(i)+put(i,D)
    if m=='leave':return setg('esp',get('ebp'))+pop(i)+setg('ebp',D)
    if m=='ret':return pop(i,4+(i.immediate16 if i.op_count else 0))+D
    if m in ('call','jmp') and size(i,0)==32:
        v=val(i,0)
        return local('d',v)+push(i,c(i.next_ip))+D if m=='call' else v
    if m.startswith('j') and i.op0_kind==K.NEAR_BRANCH32:
        return f'(select {c(i.near_branch_target)} {c(i.next_ip)} {condition(m[1:])})'
    if m.startswith('set'):return put(i,condition(m[3:]))
    if m.startswith('cmov'):return put(i,f'(select {val(i,1)} {val(i,0)} {condition(m[4:])})')
    if m=='not':return put(i,op('xor',val(i,0),c(-1)))
    if m=='xchg':
        return local('d',val(i,0))+put(i,val(i,1))+put(i,D,1)
    if m=='xadd':
        return local('a',val(i,0))+local('b',val(i,1))+local('v',op('add',A,B))+put(i,V)+put(i,A,1)+setg('flags',f'(call $alu {get("flags")} {A} {B} {V} {c(size(i,0))} {c(1)})')
    if m=='cmpxchg':
        bits=size(i,0)
        if bits not in (8,16,32):raise Unsupported('cmpxchg width')
        old=mask(get('eax'),bits)
        status=setg('flags',f'(call $alu {get("flags")} {A} {B} {mask(op("sub",A,B),bits)} {c(bits)} {c(2)})')
        replace=B if bits==32 else op('or',op('and',get('eax'),c(-1<<bits)),B)
        return local('a',old)+local('b',val(i,0))+status+f'(if {op("eq",A,B)} (then {put(i,val(i,1))}) (else {setg("eax",replace)}))'
    if m=='cmpxchg8b':
        return f'''(local.set $q (i64.load {check(i,addr(i),64,True)}))
        (global.set $flags (i32.and (global.get $flags) {c(~64)}))
        (if (i64.eq (local.get $q) (i64.or (i64.extend_i32_u (global.get $eax)) (i64.shl (i64.extend_i32_u (global.get $edx)) (i64.const 32))))
          (then (i64.store {check(i,addr(i),64,True)} (i64.or (i64.extend_i32_u (global.get $ebx)) (i64.shl (i64.extend_i32_u (global.get $ecx)) (i64.const 32))))
                (global.set $flags (i32.or (global.get $flags) (i32.const 0x40))))
          (else (global.set $eax (i32.wrap_i64 (local.get $q)))
                (global.set $edx (i32.wrap_i64 (i64.shr_u (local.get $q) (i64.const 32))))))'''
    if m in ('shld','shrd') and size(i,0)==32:
        right=1 if m=='shrd' else 0
        opx='shr_u' if right else 'shl'
        opy='shl' if right else 'shr_u'
        sf=setg('flags',f'(call $shiftFlags {get("flags")} {A} {D} {V} {c(32)} {c(right)})')
        return local('a',val(i,0))+local('b',val(i,1))+local('d',op('and',val(i,2),c(31)))+f'''(if (local.get $d) (then
            (local.set $v (i32.or (i32.{opx} (local.get $a) (local.get $d))
              (i32.{opy} (local.get $b) (i32.sub (i32.const 32) (local.get $d)))))
            {put(i,V)}
            {sf}))'''
    if m in ('inc','dec','add','sub','neg','cmp','xor','test','and','or','shl','shr','sar'):
        bits=size(i,0)
        if bits not in (8,16,32):raise Unsupported('ALU width')
        shift=m in ('shl','shr','sar')
        operation={'inc':'add','dec':'sub','neg':'sub','cmp':'sub','test':'and','shr':'shr_u','sar':'shr_s'}.get(m,m)
        a,b=(c(0),val(i,0)) if m=='neg' else (val(i,0),c(1) if m in ('inc','dec') else val(i,1))
        if shift:b=mask(b,5)
        if m=='sar' and bits<32:a=f'(i32.extend{bits}_s {a})'
        s=local('a',a)+local('b',mask(b,bits))+local('v',mask(op(operation,A,B),bits))
        if m not in ('cmp','test'):s+=put(i,V)
        if not flags:return s
        if shift:return s+setg('flags',f'(call $shiftFlags {get("flags")} {A} {B} {V} {c(bits)} {c(int(m!="shl"))})')
        kind={'add':1,'sub':2}.get(operation,0)
        status=setg('flags',f'(call $alu {get("flags")} {A} {B} {V} {c(bits)} {c(kind)})')
        if m in ('inc','dec'):
            return s+local('d',op('and',get('flags'),c(1)))+setg('flags',op('or',D,op('and',f'(call $alu {get("flags")} {A} {B} {V} {c(bits)} {c(kind)})',c(-2))))
        return s+status
    if m in ('std','cld'):
        return setg('flags',op('or' if m=='std' else 'and',get('flags'),c(1024 if m=='std' else ~1024)))
    if m=='cdq':return setg('edx',op('shr_s',get('eax'),c(31)))
    if m=='wait':
        return f'(if (i32.and (global.get $sw) (i32.const 128)) (then @@FLUSH@@ {setg("ip",c(i.ip))} {setg("fault",c(64))} unreachable))'
    if m in ('fnsave','fnstenv','frstor','fldenv'):
        p=check(i,addr(i),864 if m in ('fnsave','frstor') else 224, m in ('fnsave','fnstenv'))
        if m=='fnsave':return f'(call $fpSave {p} (i32.const 1))'
        if m=='fnstenv':return f'(call $fpSave {p} (i32.const 0))'
        if m=='frstor':return f'(call $fpRestore {p})'
        return f'(call $fpEnvLoad {p})'
    if m=='fnclex':return setg('sw',op('and',get('sw'),c(0x7f00)))
    if m in ('fnstcw','fnstsw','stmxcsr'):return put(i,get({'fnstcw':'cw','fnstsw':'sw','stmxcsr':'mxcsr'}[m]))
    if m in ('fldcw','ldmxcsr'):return setg('cw' if m=='fldcw' else 'mxcsr',val(i,0))
    if m=='cbw':return setg('eax',op('or',op('and',get('eax'),c(0xffff0000)),mask(f'(i32.extend8_s {get("eax")})',16)))
    if m=='cwde':return setg('eax',f'(i32.extend16_s {get("eax")})')
    if m=='pop' and i.op0_kind==K.MEMORY and size(i,0)==32:
        return pop(i)+put(i,D)
    if m in ('div','idiv') and size(i,0)==32:
        sign='s' if m=='idiv' else 'u'
        trap=f'@@FLUSH@@ {setg("fault",c(32))}{setg("ip",c(i.ip))}unreachable'
        return f'''(local.set $q (i64.or (i64.extend_i32_u (global.get $eax)) (i64.shl (i64.extend_i32_u (global.get $edx)) (i64.const 32))))
        (local.set $b {val(i,0)})
        (if (i32.eqz (local.get $b)) (then {trap}))
        (if (i32.and (i32.eq (local.get $b) (i32.const -1)) (i64.eq (local.get $q) (i64.const -9223372036854775808)))
          (then {trap}))
        (local.set $wide (i64.div_{sign} (local.get $q) (i64.extend_i32_{sign} (local.get $b))))
        (if (i64.ne (local.get $wide) (i64.extend_i32_{sign} (i32.wrap_i64 (local.get $wide)))) (then {trap}))
        (global.set $edx (i32.wrap_i64 (i64.rem_{sign} (local.get $q) (i64.extend_i32_{sign} (local.get $b)))))
        (global.set $eax (i32.wrap_i64 (local.get $wide)))'''
    if m in ('imul','mul') and size(i,0)==32:
        sign='s' if m=='imul' else 'u'
        x,y=(get('eax'),val(i,0)) if i.op_count==1 else (val(i,i.op_count-2),val(i,i.op_count-1))
        s=f'(local.set $q (i64.mul (i64.extend_i32_{sign} {x}) (i64.extend_i32_{sign} {y})))'+local('v','(i32.wrap_i64 (local.get $q))')
        if i.op_count==1:s+=setg('eax',V)+setg('edx','(i32.wrap_i64 (i64.shr_u (local.get $q) (i64.const 32)))')
        else:s+=put(i,V)
        overflow=f'(i64.ne (local.get $q) (i64.extend_i32_{sign} {V}))'
        return s+setg('flags',op('or',op('and',get('flags'),c(~2049)),op('mul',overflow,c(2049))))
    if m in ('sbb','adc'):
        bits=size(i,0)
        k='sub' if m=='sbb' else 'add'
        s=local('a',val(i,0))+local('b',mask(val(i,1),bits))+local('d',op('and',get('flags'),c(1)))
        s+=local('v',mask(op(k,op(k,A,B),D),bits))+put(i,V)
        s+=setg('flags',f'(call $alu {get("flags")} {A} {B} {V} {c(bits)} {c(2 if m=="sbb" else 1)})')
        return s+setg('flags',op('or',get('flags'),op('and',D,op('eq',A,B if m=='sbb' else V))))
    if m in ('imul','mul') and size(i,0) in (8,16):
        bits=size(i,0)
        def ext(v):return f'(i32.extend{bits}_s {v})' if m=='imul' else mask(v,bits)
        def low(r,v):return setg(r,op('or',op('and',get(r),c(0xffff0000)),mask(v,16)))
        a,b=(get('eax'),val(i,0)) if i.op_count==1 else (val(i,1),val(i,2))
        s=local('v',op('mul',ext(a),ext(b)))
        if i.op_count==1:
            s+=low('eax',V)
            if bits==16:s+=low('edx',op('shr_u',V,c(16)))
        else:s+=put(i,V)
        return s+setg('flags',op('or',op('and',get('flags'),c(~2049)),op('mul',op('ne',V,ext(V)),c(2049))))
    if m in ('addpd','subpd','divpd','mulpd'):
        return put(i,f'(f64x2.{m[:-2]} {val(i,0)} {val(i,1)})')
    if m in ('stosd','stosw','stosb','movsw','movsb','movsd') and i.op0_kind==K.MEMORY_ESEDI:
        bits={'b':8,'w':16,'d':32}[m[-1]]
        step=f'(select {c(-bits//8)} {c(bits//8)} {op("and",get("flags"),c(1024))})'
        v=load(i,get('esi'),bits) if m.startswith('mov') else get('eax')
        body=store(i,get('edi'),v,bits)+setg('edi',add(get('edi'),step))
        if m.startswith('mov'):body+=setg('esi',add(get('esi'),step))
        if not i.has_rep_prefix:return body
        return f'(block (loop (br_if 1 (i32.eqz {get("ecx")})) {body} {setg("ecx",add(get("ecx"),c(-1)))} (br 0)))'
    if m in ('movlpd','movhpd'):
        lane64=64 if m=='movlpd' else 64
        if i.op0_kind==K.MEMORY:
            return store(i,addr(i),f'(i64x2.extract_lane {0 if m=="movlpd" else 1} {val(i,1)})',64)
        old=val(i,0);src=val(i,1)
        if i.op1_kind==K.MEMORY:src=f'(i64.load {check(i,addr(i),64)})'
        else:src=f'(i64x2.extract_lane {0 if m=="movlpd" else 1} {src})'
        return put(i,f'(i64x2.replace_lane {0 if m=="movlpd" else 1} {old} {src})')
    if m in ('movups','movdqu','movdqa','movaps','movapd','movupd') and size(i,0)==128:
        pre=''
        if m in ('movaps','movdqa','movapd') and K.MEMORY in (i.op0_kind,i.op1_kind):
            pre=f'(if {op("and",addr(i),c(15))} (then @@FLUSH@@ {setg("ip",c(i.ip))}{setg("fault",c(16))} unreachable))'
        return pre+put(i,val(i,1))
    if m in ('andnpd','andnps','pandn') and size(i,0)==128:
        return put(i,f'(v128.andnot {val(i,1)} {val(i,0)})')
    if m in ('pand','por','pxor','andpd','orpd','xorpd','andps','orps','xorps','pcmpeqd','psubd','paddd','psubq','paddq') and size(i,0)==128:
        k={'pcmpeqd':'i32x4.eq','pand':'v128.and','por':'v128.or','pxor':'v128.xor','psubd':'i32x4.sub',
           'paddd':'i32x4.add','psubq':'i64x2.sub','paddq':'i64x2.add'}.get(m,'v128.'+m[:-2])
        return put(i,f'({k} {val(i,0)} {val(i,1)})')
    if m=='movmskps':return put(i,f'(i32x4.bitmask {val(i,1)})')
    if m in ('movsd','mulsd','addsd','subsd','divsd','sqrtsd'):
        def lane(j):
            v=val(i,j)
            return f'(f64.reinterpret_i64 {v})' if i.op_kind(j)==K.MEMORY else f'(f64x2.extract_lane 0 {v})'
        if i.op0_kind==K.MEMORY:return put(i,f'(i64.reinterpret_f64 {lane(1)})')
        v=lane(1)
        if m=='sqrtsd':v=f'(f64.sqrt {v})'
        elif m!='movsd':v=f'(f64.{m[:-2]} {lane(0)} {v})'
        old='(v128.const i32x4 0 0 0 0)' if m=='movsd' and i.op1_kind==K.MEMORY else val(i,0)
        return put(i,f'(i64x2.replace_lane 0 {old} (i64.reinterpret_f64 {v}))')
    if m in ('movss','mulss','addss','subss','divss','sqrtss'):
        def lane(j):
            v=val(i,j)
            return f'(f32.reinterpret_i32 {v})' if i.op_kind(j)==K.MEMORY else f'(f32x4.extract_lane 0 {v})'
        if i.op0_kind==K.MEMORY:return put(i,f'(i32.reinterpret_f32 {lane(1)})')
        v=lane(1)
        if m=='sqrtss':v=f'(f32.sqrt {v})'
        elif m!='movss':v=f'(f32.{m[:-2]} {lane(0)} {v})'
        old='(v128.const i32x4 0 0 0 0)' if m=='movss' and i.op1_kind==K.MEMORY else val(i,0)
        return put(i,f'(f32x4.replace_lane 0 {old} {v})')
    if m in ('mulps','addps','subps','divps'):
        return put(i,f'(f32x4.{m[:-2]} {val(i,0)} {val(i,1)})')
    if m in ('cmpps','cmppd','cmpss','cmpsd') and i.op_count==3:
        a,b=val(i,0),val(i,1)
        if m in ('cmpss','cmpsd'):
            bits=64 if m=='cmpsd' else 32
            k=f'i{bits}x{128//bits}'
            if i.op1_kind==K.MEMORY:b=f'({k}.splat {b})'
            result=f'(call $cmp {a} {b} {val(i,2)} {c(bits==64)})'
            return put(i,f'({k}.replace_lane 0 {a} ({k}.extract_lane 0 {result}))')
        return put(i,f'(call $cmp {a} {b} {val(i,2)} {c(m=="cmppd")})')
    raise Unsupported(m)

import os
FAST=os.environ.get('GENERIC')!='1'
FUSE=os.environ.get('FUSE','1')!='0'
STATUS=os.environ.get('STATUS','1')!='0'
CHAIN=os.environ.get('CHAIN','1')!='0'
CALLS={}
LOCAL=set()
EDGES={}
TABLES=set()
ROOTS=[0x5b7dbf,0xbc72d0,0xbc6fa0,0xbc6ec0,0xbc79e0,0x408860,0x4088e0,0x408a30,0x408b80,entry]
# Initializer arrays in this build. Only original guest control flow invokes them.
ROOTS += [word(p) for a,b in ((0xdd63a0,0xdd63bc),(0xdc9664,0xdd6398)) for p in range(a,b,4) if lo<=word(p)<hi]
# A block always hands back an original guest address. Direct calls leave
# the real return PC on the guest stack, including for indirect returns.
def block(start):
    lines=[];follow=[];n=0;ops=[];prev=None
    for i in decode(start,4096):
        if i.ip>=start+2048:
            follow.append(i.ip);lines.append(c(i.ip));break
        try:s=lower(i)
        except Unsupported as ex:
            lines.append(c(i.ip)+'@@FLUSH@@'+setg('fault',c(8)))
            return ''.join(lines),follow,n,(i.ip,str(i),str(ex))
        n+=1
        # Feed the package reader to the local graphics-provider adapter.
        # It resumes the original call with its stack and ECX intact.
        if i.ip==0x8579a3:
            assert i.near_branch_target==0x8fb340
            s=push(i,c(i.next_ip))+c(0x48000040)
            follow.append(0xbb9700)
        if i.ip==0xbc7314 and FAST:
            lines.append('(call $prefix)')
            ops.append(None)
        ops.append(NAMES[i.mnemonic])
        branch=None
        if STATUS and prev and i.flow_control==F.CONDITIONAL_BRANCH and s.startswith('(select '):
            cc=ops[-1][1:]
            branch=compare_branch(ops[-2],size(prev,0),cc)
            if branch:s=f'(select {c(i.near_branch_target)} {c(i.next_ip)} {branch})'
        prev=i
        lines.append(s)
        if i.flow_control!=F.NEXT:
            if i.flow_control==F.CALL:
                LOCAL.add(i.next_ip)
                if i.ip!=0x8579a3:CALLS[start]=i.near_branch_target
            elif i.flow_control==F.INDIRECT_CALL:LOCAL.add(i.next_ip)
            elif i.flow_control in (F.CONDITIONAL_BRANCH,F.UNCONDITIONAL_BRANCH):
                if abs(i.near_branch_target-i.ip)<0x1000:LOCAL.add(i.near_branch_target)
                if i.flow_control==F.CONDITIONAL_BRANCH:LOCAL.add(i.next_ip)
            if (i.mnemonic==Mnemonic.JMP and i.op0_kind==K.MEMORY and
                not i.memory_base and i.memory_index and i.memory_index_scale==4 and
                lo<=i.memory_displacement<hi):
                TABLES.add((i.ip,i.memory_displacement))
            if FUSE and i.op0_kind==K.NEAR_BRANCH32:
                if i.flow_control==F.UNCONDITIONAL_BRANCH:
                    EDGES[start]=(s,(i.near_branch_target,),None)
                elif i.flow_control==F.CONDITIONAL_BRANCH and s.startswith('(select '):
                    EDGES[start]=(s,(i.near_branch_target,i.next_ip),branch or condition(NAMES[i.mnemonic][1:]))
            if i.flow_control in (F.CALL,F.UNCONDITIONAL_BRANCH,F.CONDITIONAL_BRANCH):
                follow.append(i.near_branch_target)
            if i.flow_control in (F.CALL,F.INDIRECT_CALL,F.CONDITIONAL_BRANCH):
                follow.append(i.next_ip)
            break
    else:lines.append(c(hi))
    if STATUS:discard_overwritten(lines,ops)
    return ''.join(lines),follow,n,None

OBSERVED=Path(__file__).with_name('observed.txt')
BATCH=384
def expand(queue,known,cap,failures):
    q=deque(queue)
    compiled={}
    while q and len(compiled)<cap:
        v=q.popleft()
        if v in known or not lo<=v<hi:continue
        text,edges,n,error=block(v)
        if error:failures[error[0]]=error[1:]
        known.add(v)
        compiled[v]=(text,n)
        q.extend(edges)
    return compiled

def switch_roots():
    # MSVC absolute indexed jumps. Adjacent tables can share a contiguous
    # run of local targets. Keep the actual indexed load and jump at runtime.
    targets=set()
    for pc,table in sorted(TABLES):
        run=[]
        for p in range(table,min(table+4096,hi-3),4):
            va=word(p)
            if not lo<=va<hi or abs(va-pc)>0x10000:break
            run.append(va)
        if len(run)>=2:targets.update(run)
    return targets

def callback_roots():
    # The embedded script VM registers libraries using pairs of a name
    # pointer and a function pointer in .rdata. Require terminated identifiers.
    section=next(s for s in pe.sections if s.Name.rstrip(b'\0')==b'.rdata')
    a=base+section.VirtualAddress
    end=a+section.Misc_VirtualSize
    for p in range(a,end-7,4):
        fn=word(p+4)
        if not lo<=fn<hi or fn%16:continue
        name=word(p)
        if a<=name<end and re.match(rb'[a-zA-Z_][a-zA-Z0-9_.]{0,63}\0',read(name,min(65,end-name))):
            yield fn

def compile_image(extra=(),limit=55000):
    known=set()
    failures={}
    compiled=expand([*ROOTS,*extra],known,limit,failures)
    # Grow monotonically. Each newly observed target has a separate frontier.
    for token in OBSERVED.read_text().split():
        compiled.update(expand([int(token,16)],known,BATCH,failures))
    # Expand last so speculative roots cannot crowd out profiled code.
    switches=switch_roots()-known
    extra_blocks=expand(sorted(switches),known,max(12000,len(switches)),failures)
    compiled.update(extra_blocks)
    print(f'Added {len(switches)} switch targets, {len(extra_blocks)} blocks including successors')
    callbacks=set(callback_roots())-known
    extra_blocks=expand(sorted(callbacks),known,max(6000,len(callbacks)),failures)
    compiled.update(extra_blocks)
    print(f'Added {len(callbacks)} callbacks, {len(extra_blocks)} blocks including successors')
    # Prioritize short continuations at the end of each frontier. In
    # particular a CALL may already be known but its return site is missing.
    n=len(compiled)
    for _ in range(8):
        local=sorted(LOCAL-known)
        if not local:break
        compiled.update(expand(local,known,min(len(local),18000+n-len(compiled)),failures))
    print(f'Added {len(compiled)-n} local continuations')
    emit(compiled,failures)

CACHE='eax ecx edx ebx esp ebp esi edi flags'.split()
NO_CACHE=('(call $prefix)','(call $st ','(call $fpPush','(call $fpPop','(call $fpSet')
def optimize_block(text):
    if any(x in text for x in NO_CACHE):return text.replace('@@FLUSH@@','')
    used=[r for r in CACHE if f'(global.get ${r})' in text or f'(global.set ${r} ' in text]
    mod=[r for r in CACHE if f'(global.set ${r} ' in text]
    idx={r:CACHE.index(r) for r in CACHE}
    for r in used:
        text=text.replace(f'(global.get ${r})',f'(local.get $r{idx[r]})')
        text=text.replace(f'(global.set ${r} ',f'(local.set $r{idx[r]} ')
    flush=''.join(f'(global.set ${r} (local.get $r{idx[r]}))' for r in mod)
    text=text.replace('@@FLUSH@@',flush)
    loads=''.join(f'(local.set $r{idx[r]} (global.get ${r}))' for r in used)
    stores=''.join(f'(global.set ${r} (local.get $r{idx[r]}))' for r in mod)
    return loads+text+stores

def preamble(compiled,offset=None):
    code=['(module', (ROOT/'driver-wasm-port/runtime/cpu.wat').read_text()]
    code.append((ROOT/'driver-wasm-port/runtime/registers.wat').read_text())
    code.append((ROOT/"driver-wasm-port/runtime/x87.wat").read_text())
    for g in GPR:code.append(f'(global ${g} (export "{g}") (mut i32) {c(0)})')
    for j in range(8):code.append(f'(global $x{j} (export "x{j}") (mut v128) (v128.const i32x4 0 0 0 0))')
    code.append('(func (export "loadXmm") '+''.join(setg(f'x{j}',f'(v128.load {c(1024+16*j)})') for j in range(8))+')')
    code.append('(func (export "saveXmm") '+''.join(f'(v128.store {c(1024+16*j)} {get(f"x{j}")})' for j in range(8))+')')
    code.append('(type $block (func (result i32)))')
    if offset is None:
        code.append(f'(table (export "blocks") {len(compiled)+1} funcref)')
    else:
        # Developer discovery only. Link new functions into a paused instance.
        # The browser gets a self-contained, offline-built image.
        body='\n'.join(code[1:])
        imports=['(import "cpu" "blocks" (table 1 funcref))']
        def replace(m):
            imports.append(f'(import "cpu" "{m[1]}" (global ${m[1]} (mut {m[2]})))')
            return ''
        body=re.sub(r'^\(global \$(\w+) .*?\(mut (i32|v128)\) .*$',replace,body,flags=re.M)
        body=re.sub(r'^\(memory \(export "memory"\) (.+)\)$',lambda m:imports.append(f'(import "cpu" "memory" (memory {m[1]}))') or '',body,flags=re.M)
        code=['(module',*imports,body]
    for fn in ('sin','cos','tan','atan2'):
        params='f64 f64' if fn=='atan2' else 'f64'
        code.insert(1,f'(import "math" "{fn}" (func ${fn} (param {params}) (result f64)))')
    return code

def dispatcher():
    return f'''(func $run (export "run") (param $start i32)(param $fuel i32)(result i32)
        (local $slot i32)
        local.get $fuel global.set $budget
        local.get $start global.set $ip
        i32.const 0 global.set $fault
        i32.const 0 global.set $steps
        (block $end (loop $dispatch
          (br_if $end (i32.ge_u (global.get $steps) (local.get $fuel)))
          (br_if $end (i32.ge_u (i32.sub (global.get $ip) {c(lo)}) {c(hi-lo)}))
          global.get $ip i32.const 2 i32.shl i32.load offset={LIMIT-lo*4} local.tee $slot
          i32.eqz br_if $end
          local.get $slot call_indirect (type $block) global.set $ip
          global.get $steps i32.const 1 i32.add global.set $steps
          global.get $fault i32.eqz br_if $dispatch))
        global.get $ip)'''

def emit(compiled,failures,offset=None):
    code=preamble(compiled,offset)
    grouped=set()
    entries={}
    if offset is None:
        code.append('(global $budget (mut i32) (i32.const 0))')
        groups=list(regions(compiled,EDGES)) if FUSE else []
        if CHAIN:
            entries={a:f'$b{a:x}' for a in compiled}
            for members in groups:
                for k,a in enumerate(members):entries[a]=f'$g{members[0]:x} (i32.const {k})'
        if FUSE:
            for members in groups:
                code.append(emit_region(members,compiled,EDGES,entries,CALLS))
                grouped.update(members)
    for va,(text,n) in compiled.items():
        if va in grouped:continue
        body=optimize_block(text)
        if CALLS.get(va) in entries:body+=chain(CALLS[va],entries)
        elif va in EDGES:
            _,targets,_=EDGES[va]
            if len(targets)==1 and targets[0] in entries:body+=chain(targets[0],entries)
        code.append(f'(func $b{va:x} (type $block) {LOCALS} {body})')
    code.append(f'(elem (i32.const {offset or 1}) '+ ' '.join(f'$b{va:x}' for va in compiled)+')')
    if offset is not None:return wasmtime.wat2wasm('\n'.join(code)+')')
    code.append(dispatcher()+")")
    # Keep only the address order and counters while Wasmtime assembles
    # the full image. It needs its own copy of the text during parsing.
    instructions=sum(t[1] for t in compiled.values())
    addresses=list(compiled)
    num_compiled=len(compiled)
    compiled.clear()
    EDGES.clear()
    entries.clear()
    wat='\n'.join(code).encode()
    code.clear()
    blob=wasmtime.wat2wasm(wat)
    # Inject a name section entry for $run so the DevTools profiler shows it
    # by name instead of wasm-function[N]. wat2wasm drops WAT labels for most
    # functions; we add one custom section naming the run dispatcher.
    # Wasm custom section: 0x00, uleb122 size, uleb122 name_len, bytes name,
    # bytes content. size covers name_len+name+content.
    def _uleb122(n):
        out=bytearray()
        while True:
            b=n&0x7f; n>>=7
            if n: out.append(b|0x80)
            else: out.append(b); break
        return bytes(out)
    _run_index=6+len(groups)+num_compiled
    _name=b'name'
    _fn_content=_uleb122(1)                      # num functions
    _fn_content+=_uleb122(_run_index)
    _fn_content+=_uleb122(4)+b'$run'
    _subsection=bytes([1])+_uleb122(len(_fn_content))+_fn_content
    _name_section=_uleb122(len(_name))+_name+_subsection
    blob=blob+bytes([0])+_uleb122(len(_name_section))+_name_section
    (OUT/'driver.wasm').write_bytes(blob)
    (OUT/'dispatch.bin').write_bytes(struct.pack(f'<{len(addresses)}I',*addresses))
    (OUT/'missing.json').write_text(json.dumps({hex(k):v for k,v in failures.items()},indent=1))
    (OUT/'layout.json').write_text(json.dumps(dict(metadata(),lo=lo,hi=hi,limit=LIMIT,pageMap=LIMIT+0x3000000,roots=ROOTS)))
    stats=dict(blocks=len(addresses),grouped=len(grouped),instructionsWithOverlap=instructions,
        bytes=len(blob),stops=len(failures),reasons=dict(Counter(k for _,k in failures.values()).most_common()))
    (OUT/'coverage.json').write_text(json.dumps(stats,indent=2))
    print(str(stats)[:420])
if __name__=='__main__':
    import sys
    extra=Path(__file__).with_name('roots.txt')
    compile_image([int(a,16) for a in extra.read_text().split()] if extra.exists() else [],int(sys.argv[1]) if len(sys.argv)>1 else 55000)
