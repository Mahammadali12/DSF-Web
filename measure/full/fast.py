"""Opt-in relaxed arithmetic for closed PE programs with no external x87 observers.

Accept only understood stack operations. Compile each leaf twice and test
the actual thread's CW and empty tags on entry. Keep strict as fallback.
"""
import re
from iced_x86 import Decoder,FlowControl as F,Mnemonic as M

modes=('plain','context','slots','fast')
names={v:k for k,v in vars(M).items() if k.isupper()}
math=set('FLD FLDZ FLD1 FST FSTP FXCH FADD FADDP FSUB FSUBP FSUBR FSUBRP FMUL FMULP FDIV FDIVP FDIVR FDIVRP FSQRT FUCOMI FUCOMIP'.split())
# Other permitted instructions can change state in strict functions, but
# cannot expose accrued status. Unknown observers disable FP elision globally.
allowed=math|set('FNINIT FLDCW FNSTCW FILD FISTP FCMOVNE FCHS'.split())
def safe_image(data):
    for i in Decoder(32,data):
        name=names[i.mnemonic]
        if (name.startswith('F') and name not in allowed or
            name.startswith(('XSAVE','XRSTOR')) or name in ('WAIT','EMMS') or
            i.is_invalid):return False
    return True

# An unlowered arithmetic producer is not an observer. Keep it strict in
# its own body. With an open return graph even a different function's
# status read can see sticky flags, so unknown observers still veto elision.
strict_producers=set('FIADD FISUB FISUBR FIMUL FIDIV FIDIVR FABS FCMOVB FCMOVNBE FIST'.split())
def observable(ins):
    return any(i.is_invalid or
               (names[i.mnemonic].startswith('F') and
                names[i.mnemonic] not in allowed|strict_producers) or
               names[i.mnemonic].startswith(('XSAVE','XRSTOR')) or
               names[i.mnemonic] in ('WAIT','EMMS') for i in ins)

# Integer operands through 32 bits widen exactly to binary64. Never
# pre-round them to float. Mixed integer bodies only get a PC53 clone.
integer_ops=set('FIADD FISUB FISUBR FIMUL FIDIV FIDIVR FILD'.split())
local_ops=math|integer_ops|set('FABS FCHS FCMOVB FCMOVNBE'.split())
def eligible(ins,pcs):
    return all(names[ins[p].mnemonic] in local_ops or
               not names[ins[p].mnemonic].startswith('F') for p in pcs)

def count_fp(i,relaxed):
    return f'PE_X87({i.ip}u,{int(relaxed)});' if names[i.mnemonic].startswith('F') else ''

class Strict(Exception):pass
def need(ok):
    if not ok:raise Strict

def lower(s,d,typ,local):
    """Emit one accepted x87 instruction. All sources use pre-pop depth."""
    def slot(i):
        i=int(i)
        need(0<=i<d)
        return f's{d-i-1}' if local else f'c->st[(c->top+{i})&7]'
    def operand(x):
        m=re.fullmatch(r'FX_REG\((\d)\)',x)
        if m:return slot(m[1])
        m=re.fullmatch(r'fx_integer_load\((MR(16|32)\(.+\)),\2\)',x)
        if m:
            need(typ=='double')
            return f'((int{m[2]}_t)({m[1]}))'
        m=re.fullmatch(r'fx_unpack\(MR(32|64)\((.+)\),\1\)',x)
        need(m)
        return f'MRF{m[1]}({m[2]})'
    def cast(x):return f'(({typ})({x}))'
    m=re.fullmatch(r'\{FX_PUSH\((.+)\);\}',s)
    if m or s in ('{FX_CANCEL();FPUSH(0.0);}','{FX_CANCEL();FPUSH(1.0);}'):
        need(d<8)
        v=operand(m[1]) if m else ('0' if '0.0' in s else '1')
        dst=f's{d}' if local else 'c->top=(c->top-1)&7;c->st[c->top]'
        return '{'+typ+' tmp='+cast(v)+';'+dst+'=tmp;}',d+1
    need(s.startswith('{') and s.endswith(';}'))
    pop=s.endswith('FPOP();}')
    expr=s[1:-1].removesuffix('FPOP();')
    def finish(stmt):
        return '{'+stmt+('c->top=(c->top+1)&7;' if pop and not local else '')+'}',d-int(pop)
    a=slot(0)
    m=re.fullmatch(r'MR(32|64)\((.+)\)=FX_STORE\(\1\);',expr)
    if m:return finish(f'MRF{m[1]}({m[2]})={a};')
    m=re.fullmatch(r'FX_(COPY|SWAP)\((\d)\);',expr)
    if m:
        b=slot(m[2])
        if m[1]=='COPY':return finish(f'{b}={a};')
        return finish(f'{typ} tmp={a};{a}={b};{b}=tmp;')
    # FUCOMI sets integer flags from a quiet comparison. Preserve unordered
    # behavior and the optional pop using the same FCOMI macro as strict.
    m=re.fullmatch(r'FX_CANCEL\(\);FCOMI\(ST\(0\), ST\((\d)\)\); *',expr)
    if m:return finish(f'FCOMI({a},{slot(m[1])});')
    if expr=='FX_CANCEL();ST(0) = -ST(0);':return finish(f'{a}=-{a};')
    if expr=='FX_CANCEL();ST(0) = fabs(ST(0));':
        return finish(f'{a}=__builtin_fabs({a});')
    m=re.fullmatch(r'FX_CANCEL\(\);if \((_r_cf|!\(_r_cf\|\|_r_zf\))\) ST\(0\) = ST\((\d)\);',expr)
    if m:return finish(f'if({m[1]}){a}={slot(m[2])};')
    if expr=='FX_ROOT();':
        fn='__builtin_sqrtf' if typ=='float' else '__builtin_sqrt'
        return finish(f'{a}={fn}({a});')
    m=re.fullmatch(r'FX_OP\((\d),(.+),FX_(ADD|SUB|MUL|QUOTIENT),([01])\);',expr)
    if m:idx,src,op,rev=m.groups()
    else:
        m=re.fullmatch(r'FX_DIV\((\d),(.+),([01])\);',expr)
        need(m)
        idx,src,rev=m.groups()
        op='DIV'
    dest=slot(idx)
    x,y=cast(dest),cast(operand(src))
    if rev=='1':x,y=y,x
    sign={'ADD':'+','SUB':'-','MUL':'*','DIV':'/','QUOTIENT':'/'}[op]
    return finish(f'{dest}={x}{sign}{y};')

def specialize(ins,lines,typ,local,allow_result=False):
    todo=[(lines[0][0],0)]
    depths={}
    result=dict(lines)
    while todo:
        pc,d=todo.pop()
        if pc in depths:
            need(depths[pc]==d)
            continue
        depths[pc]=d
        need(pc in result)
        i=ins[pc]
        name=names[i.mnemonic]
        if i.mnemonic==M.UD2:
            need(d==0 and 'fault(' in result[pc])
            continue
        if i.flow_control in (F.CALL,F.INDIRECT_CALL):
            # No virtual slot may cross a call. The wrapper saves all
            # GPRs and flags, and exits immediately on an unwind.
            need(d==0 and 'invoke(' in result[pc] and 'LR_FF;' in result[pc])
            cw=639 if typ=='double' else 127
            result[pc]+=f'if(c->top || t->x87_busy || c->fcw!={cw}u)return tail(t,{pc}u,{i.next_ip}u);'
            todo.append((i.next_ip,d))
            continue
        if name in local_ops:
            result[pc],d=lower(result[pc],d,typ,local)
        else:
            need(not name.startswith('F') and not re.search(r'FX_|c->(?:st|top|fcw|fsw)',result[pc]))
        f=i.flow_control
        if f==F.RETURN:
            if d:
                # One binary64 result escapes via real x87 ST(0). A caller
                # expecting no value resumes on its synchronized router arm.
                need(allow_result and d==1 and typ=='double' and local)
                result[pc]='FPUSH(s0);'+result[pc]
            continue
        need(f in (F.NEXT,F.CONDITIONAL_BRANCH,F.UNCONDITIONAL_BRANCH))
        if f!=F.NEXT:todo.append((i.near_branch_target,d))
        if f!=F.UNCONDITIONAL_BRANCH:todo.append((i.next_ip,d))
    # Exclude only decoded NOPs proven dead by the depth walk. Every
    # branch target was visited above, and the page cases remain intact.
    need(all(pc in depths or ins[pc].mnemonic==M.NOP for pc in result))
    return result,max(depths.values())

def predicates(lines,labels,live,base,ins,stats):
    # Collapse CMP/Jcc only if the comparison flags die on both outgoing
    # edges and no branch can enter directly at Jcc within this fused body.
    cases={'E':'==','NE':'!=','A':'>','B':'<','G':'>','L':'<'}
    result=lines.copy()
    for j,((p,s),(q,b)) in enumerate(zip(lines,lines[1:])):
        if ins[p].mnemonic!=M.CMP or q in labels or live[q-base]:continue
        cmp=re.fullmatch(r'\{\{ uint32_t _a=([^,]+),_b=([^,]+),_r=_a-_b; FLAGS_SUB_M\(_a,_b,_r,32,0x..u\); \}\}',s)
        branch=re.fullmatch(r'if\(CC_(\w+)\)(goto L\d+;)',b)
        if not cmp or not branch or branch[1] not in cases:continue
        cast='int32_t' if branch[1] in ('G','L') else 'uint32_t'
        result[j]=(p,f'{{{cast} lhs=({cast})({cmp[1]}),rhs=({cast})({cmp[2]});if(lhs{cases[branch[1]]}rhs){branch[2]}}}')
        result[j+1]=(q,';')
        stats['predicates']+=1
    return result

straight={}
def versions(root,lines,labels,ins,mode,save,stats):
    if not any(names[ins[p].mnemonic] in math for p,s in lines):return '',''
    prefix=guard=''
    for typ,cw in [('float',127),('double',639)]:
        if typ=='float' and any(names[ins[p].mnemonic] in integer_ops for p,s in lines):continue
        local=mode!='plain'
        try:result,n=specialize(ins,lines,typ,local,mode=='fast')
        except Strict:
            if typ=='float' and mode=='fast':continue
            raise
        name=f'relaxed{cw}_{root}'
        body='\n'.join((f'L{p}:;' if p in labels else '')+count_fp(ins[p],True)+result[p] for p,s in lines)
        init='LR_ENTER;'
        if mode=='context':
            init=''
            body=re.sub(r'\b_r_(\w+)',r'c->\1',body.replace(save,''))
            prefix+='#undef RG_\n#define RG_(x) c->x\n'
        if local:init+=typ+' '+','.join(f's{k}' for k in range(n))+';'
        init+=f'\n#ifdef TRACE_RELAXED\nTRACE_RELAXED(t,{root}u);\n#endif\n'
        # Export only straight, returning, call-free snippets with a
        # balanced FP stack. No saved locals can escape through a fault.
        if (mode=='fast' and not labels and len(lines)<=40 and
            all(ins[p].flow_control==F.NEXT for p,_ in lines[:-1]) and
            ins[lines[-1][0]].flow_control==F.RETURN and 'FPUSH(' not in body
            and 'fault(' not in body and body.endswith(save+'return RETURNED;')):
            straight[root,cw]=init.removeprefix('LR_ENTER;')+body.removesuffix(save+'return RETURNED;')
        qual='' if 'invoke(' in body else 'restrict '
        prefix+=f'static inline int {name}(Thread*{qual}t){{CPU*c=&t->cpu;{init}\n{body}\n}}\n'
        if mode=='context':prefix+='#undef RG_\n#define RG_(x) _r_##x\n'
        guard+=f'if(c->fcw=={cw}u)return {name}(t);'
    stats['relaxed bodies']+=1
    stats['max depth']=max(n,stats['max depth'])
    return prefix,'if(!c->top && !t->x87_busy){'+guard+'}\n'
