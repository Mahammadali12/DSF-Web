"""Remove arithmetic status writes that cannot reach an observation point."""

# These operations unconditionally replace the six arithmetic flags. Restrict
# forwarding to straight-line sequences of ordinary operations. A fault in a
# later checked access must still see the last retired instruction's flags.
WRITES={'cmp','test','add','sub','neg','and','or','xor'}
PASS={'mov','movzx','movsx','movss','movaps','movups','movd','movdqa',
      'movdqu','lea','nop','push','pop','not','bswap','cdq','cwde'}
SAVES=''.join(f'(local $p{r} i32)' for r in 'abv')

def discard_overwritten(lines,ops):
    prev=None
    for k,op in enumerate(ops):
        if op in PASS:continue
        if op not in WRITES:
            prev=None
            continue
        if prev is not None:
            src=lines[prev]
            pos=src.rindex('(global.set $flags ')
            flags=src[pos:]
            lines[prev]=src[:pos]
            if any('@@FLUSH@@' in lines[j] for j in range(prev+1,k+1)):
                # Save operands once, materialize only on the exceptional edge.
                for r in 'abv':
                    value=f'(local.get ${r})'
                    if value in flags:
                        lines[prev]+=f'(local.set $p{r} {value})'
                        flags=flags.replace(value,f'(local.get $p{r})')
                for j in range(prev+1,k+1):
                    lines[j]=lines[j].replace('@@FLUSH@@',flags+'@@FLUSH@@')
        prev=k

def compare_branch(op,bits,cc):
    # Operands are already narrowed and in locals. Flags are still live on
    # both exits. Branch directly on the original compare where possible.
    if op not in WRITES:return
    if cc in ('e','ne'):
        return '(i32.eqz (local.get $v))' if cc=='e' else '(local.get $v)'
    if op!='cmp':return
    cmp={'b':'lt_u','ae':'ge_u','be':'le_u','a':'gt_u',
         'l':'lt_s','ge':'ge_s','le':'le_s','g':'gt_s'}.get(cc)
    if cmp and (bits==32 or cmp.endswith('_u')):
        return f'(i32.{cmp} (local.get $a) (local.get $b))'
