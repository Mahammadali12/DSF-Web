"""Backward x86 flag liveness. A call exposes all incoming and outgoing flags."""
from array import array
from iced_x86 import Decoder, FlowControl as F, Mnemonic as M, RflagsBits as R

# Map iced bits to the MIT CPU mask order. Undefined flags are never kills.
ALL = 63
MASK = [sum(1 << n for n, bit in enumerate((R.CF,R.PF,R.AF,R.ZF,R.SF,R.OF))
            if x & bit) for x in range(64)]
# Only trust unconditional writes implemented by the lifted arithmetic macros.
# This excludes variable shifts, REP with a zero count and x87 status writes.
WRITERS = {M.ADD,M.SUB,M.ADC,M.SBB,M.CMP,M.NEG,M.INC,M.DEC,M.AND,M.OR,M.XOR,M.TEST}

def analyze(data, marks, base, verbose=True):
    dec = Decoder(32, data, ip=base)
    starts = array('I', (p for p,n in enumerate(marks) if 0 < n <= 15))
    size = len(marks)
    read, kill = bytearray(size), bytearray(size)
    # Missing or non-instruction destinations retain the initial all-live mask.
    before = bytearray([ALL]) * (size+16)
    after = bytearray([ALL]) * size
    edges = {}
    barriers = 0
    for p in starts:
        dec.position=p
        dec.ip=base+p
        i=dec.decode()
        assert i.len==marks[p] and not i.is_invalid
        f=i.flow_control
        if f in (F.UNCONDITIONAL_BRANCH,F.CONDITIONAL_BRANCH):
            dest=i.near_branch_target-base
            if not 0<=dest<size:dest=size
            edges[p]=(dest, f==F.CONDITIONAL_BRANCH)
        elif f!=F.NEXT:
            read[p]=ALL
            barriers+=1
            continue
        read[p]=MASK[i.rflags_read & ALL]
        if i.mnemonic in WRITERS:
            kill[p]=MASK[(i.rflags_written | i.rflags_set | i.rflags_cleared) & ALL]
    # Solve from all-live. Leaving unresolved cycles live is conservative.
    rounds=0
    while True:
        changed=False
        rounds+=1
        for p in reversed(starts):
            if read[p]==ALL and not kill[p]:continue
            out=before[p+marks[p]]
            if p in edges:
                dest,fall=edges[p]
                out=before[dest] | (out if fall else 0)
            after[p]=out
            val=read[p] | (out & ~kill[p])
            if val!=before[p]:
                assert val & ~before[p]==0
                before[p]=val
                changed=True
        if not changed:break
    if verbose:
        print('liveness rounds',rounds,'opaque boundaries',barriers,'direct branches',len(edges),
              'arithmetic writers',sum(bool(x) for x in kill),
              'defined bits',sum(x.bit_count() for x in kill),
              'dead defined bits',sum((kill[p]&~after[p]).bit_count() for p in starts),flush=True)
    return after

if __name__=='__main__':
    def check(code,want):
        data=bytes.fromhex(code)
        marks=bytearray(len(data))
        for i in Decoder(32,data):marks[i.ip]=i.len
        got=analyze(data,marks,0,False)[0]
        assert got==want,(code,got,want)
    for barrier in ('e800000000','ffd0','ffe0','c3','eb7f'):
        check('01c0'+barrier+'01d8c3',ALL)
    check('01c0 01d8 c3',0)
    check('01c0 11d8 c3',1)       # ADC reads carry
    check('01c0 ffc0 c3',1)       # INC preserves carry
    check('01c0 d3e0 c3',ALL)     # zero shift
    check('01c0 7402 01d8 01d8 c3',8)
    check('01c0 7402 01d8 c3',ALL)
    check('01c0 75fe 01d8 c3',ALL) # preserve across ambiguous cycles
    print('liveness boundary and branch tests passed')
