"""Emit x87 operations that need operand bits or a wider exponent than binary64."""
import lift

def lower(lifter,ins):
    m=ins.mnemonic
    args=ins.operands
    def reg(op):
        if op.type!=lift.X86_OP_REG or not lift.X86_REG_ST0<=op.reg<=lift.X86_REG_ST7:
            raise lift.Unsupported(m)
        return op.reg-lift.X86_REG_ST0
    def operand(op):
        if op.type==lift.X86_OP_REG:return f'FX_REG({reg(op)})'
        if op.type!=lift.X86_OP_MEM or op.size not in (4,8):raise lift.Unsupported(m)
        w=op.size*8
        return f'fx_unpack(MR{w}{lifter.ea(op.mem)},{w})'
    if m in ('fcomi','fcomip','fcompi','fucomi','fucomip','fucompi'):
        pop=m.endswith(('ip','pi'))
        return f'FX_COMPARE_I({reg(args[-1])},{int(m.startswith("fu"))});'+('FPOP();' if pop else '')
    if m=='fchs':return 'FX_NEGATE();'
    if m=='fabs':return 'FX_ABS();'
    if m in ('fsin','fcos'):return f'FX_TRIG({int(m=="fcos")});'
    if m=='fxam':return 'FX_EXAMINE();'
    if m in ('fprem','fprem1'):return f'FX_REMAINDER({int(m=="fprem1")});'
    if m=='fptan':return 'FX_TAN();'
    if m in ('fyl2x','frndint','f2xm1','fscale','fldln2','fldl2e'):
        return f'FX_EXP_OP({m.upper()}_87);'
    if m=='fldcw':
        return f'FX_CONTROL(MR16{lifter.ea(args[0].mem)});'
    if m=='fld' and args[0].type==lift.X86_OP_MEM and args[0].size==10:
        return f'FX_PUSH(FX_EXT_LOAD({lifter.ea(args[0].mem)}));'
    if m in ('fild','fist','fistp','fisttp'):
        w=args[0].size*8
        if w not in (16,32,64):raise lift.Unsupported(m)
        mem=f'MR{w}{lifter.ea(args[0].mem)}'
        if m=='fild':return f'FX_PUSH(fx_integer_load({mem},{w}));'
        return f'{mem}=FX_INT_STORE({w},{int(m=="fisttp")});'+('FPOP();' if m.endswith('p') else '')
    if m in ('fnstenv','fstenv','fnsave','fsave'):
        if 0x66 in ins.prefix:raise lift.Unsupported('16-bit x87 environment')
        return f'fx_save(c,{lifter.ea(args[0].mem)},{int(m.endswith("save"))});'
    if m in ('fnstsw','fstsw'):
        return ' '.join(lifter.insn(ins,set())).replace('fsw_get(c)','fx_status(c)')
    if m in ('finit','fninit'):
        return 'FX_INIT();'
    if m in ('fld','fldl') and (args[0].type==lift.X86_OP_REG or args[0].size in (4,8)):
        return f'FX_PUSH({operand(args[0])});'
    if m in ('fst','fstp'):
        op=args[0]
        if op.type==lift.X86_OP_REG:stmt=f'FX_COPY({reg(op)});'
        elif op.size in (4,8):
            w=op.size*8
            stmt=f'MR{w}{lifter.ea(op.mem)}=FX_STORE({w});'
        elif op.size==10:stmt=f'FX_EXT_STORE({lifter.ea(op.mem)});'
        else:raise lift.Unsupported(m)
        return stmt+('FPOP();' if m=='fstp' else '')
    if m=='fxch':return f'FX_SWAP({reg(args[-1]) if args else 1});'
    if m=='fsqrt':return 'FX_ROOT();'
    kinds={'fadd':'FX_ADD','fsub':'FX_SUB','fsubr':'FX_SUB','fmul':'FX_MUL',
           'fdiv':'FX_QUOTIENT','fdivr':'FX_QUOTIENT'}
    base=m.removesuffix('p')
    if m.startswith('fi') and 'f'+m[2:] in kinds:
        w=args[0].size*8
        if w not in (16,32):raise lift.Unsupported(m)
        src=f'fx_integer_load(MR{w}{lifter.ea(args[0].mem)},{w})'
        return f'FX_OP(0,{src},{kinds["f"+m[2:]]},{int(m.endswith("r"))});'
    if base in kinds:
        pop=m.endswith('p')
        if pop:
            dst=reg(args[0]) if args else 1
            src='FX_REG(0)'
        else:
            if len(args) not in (1,2):raise lift.Unsupported(m)
            dst=reg(args[0]) if len(args)==2 else 0
            src=operand(args[-1])
        reverse=int(base.endswith('r'))
        code=(f'FX_DIV({dst},{src},{reverse});' if base.startswith('fdiv') else
              f'FX_OP({dst},{src},{kinds[base]},{reverse});')
        return code+('FPOP();' if pop else '')
    return None
