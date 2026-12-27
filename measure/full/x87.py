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
        else:return None
        return stmt+('FPOP();' if m=='fstp' else '')
    if m=='fxch':return f'FX_SWAP({reg(args[-1]) if args else 1});'
    if m=='fsqrt':return 'FX_ROOT();'
    if m in ('fdiv','fdivr','fdivp','fdivrp'):
        pop=m.endswith('p')
        if pop:
            dst=reg(args[0]) if args else 1
            src='FX_REG(0)'
        else:
            if len(args) not in (1,2):raise lift.Unsupported(m)
            dst=reg(args[0]) if len(args)==2 else 0
            src=operand(args[-1])
        return f'FX_DIV({dst},{src},{int("r" in m)});'+('FPOP();' if pop else '')
    return None
