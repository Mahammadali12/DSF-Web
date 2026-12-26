"""Reference fixtures run original game routines in Unicorn i386, with no API stubs."""
import sys, random, json, struct, hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from image import *
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_BLOCK, UC_HOOK_MEM_INVALID, UcError
import unicorn.x86_const as reg
import unicorn
GPR='EAX ECX EDX EBX ESP EBP ESI EDI EFLAGS'.split()
REG=[getattr(reg,'UC_X86_REG_'+x) for x in GPR]
OBJ,DESC,INDICES,VEC,META,SRC,DST,STACK=0x200000,0x220000,0x221000,0x222000,0x223000,0x230000,0x240000,0x2ff000
END=0x310000
N=0x100000
cases=[]
def fixture(fn,n=4,dirty=False,seed=1,invalid=False):
    buffer=bytearray(N)
    rng=random.Random(seed)
    def write(p,*vals):
        struct.pack_into('<'+'I'*len(vals),buffer,p-OBJ,*vals)
    write(STACK,END,DST,SRC)
    write(OBJ+0x24,DESC,DESC+0x40)
    write(DESC,0,n,VEC,META,INDICES)
    write(OBJ+0x1824c,SRC)
    write(OBJ+0x18240,DST)
    write(OBJ+0x182a0,*([0xffffffff]*4))
    for j in range(n):
        write(INDICES+8*j,0,(j*2<<8)|((j*2+1)<<16))
        write(META+8*j,j+100,j*2+1)
        vals=[rng.getrandbits(32) for _ in range(4)]
        write(VEC+j*16,*vals)
        for k in (0,1):
            for dst in (SRC,DST):
                write(dst+(2*j+k)*32,*vals,0,0,0,0)
            write(DST+(2*j+k)*32+16,0 if dirty and j%2==0 else 1)
    if fn==0xbc72d0 and seed>=501:
        offset=DST+n//2*64
        if seed==501:write(offset+16,0)
        else:
            write(offset,0x12345678)
            if seed==503:write(OBJ+0x182a0,0)
    if fn==0x5b7dbf:
        for off,v in zip((4,16),[(-5.,3.),(-2.,3.),(2.,2.),(-0.,-1.),(1e-22,1e22)][seed]):
            struct.pack_into('<f',buffer,STACK+off-OBJ,v)
    if fn==0x408860:
        for p in (OBJ,SRC):
            struct.pack_into('<4f',buffer,p-OBJ,*[rng.uniform(-1024,1024) for _ in range(4)])
    if fn==0xbc6ec0:
        write(STACK+4,DESC)
        write(OBJ+0x1d0d0+4,0x228000)
        write(0x228000,1,0x01000000,0)
    if fn in (0x4085d0,0x417500):
        write(STACK+12,VEC,META)
        for a in (SRC,VEC,META):
            write(a,*[rng.getrandbits(32) for _ in range(4)])
        if invalid:
            # Trigger a fault after SUB ESP but before the next status write.
            write(STACK+12,0x310000)
    args=[rng.getrandbits(32) for _ in range(8)]+[0x202]
    args[4]=STACK;args[1]=0 if invalid else OBJ
    u=Uc(UC_ARCH_X86,UC_MODE_32)
    u.mem_map(base,len(image));u.mem_write(base,image)
    u.mem_map(OBJ,N);u.mem_write(OBJ,bytes(buffer))
    for r,v in zip(REG,args):u.reg_write(r,v)
    for k in range(8):u.reg_write(reg.UC_X86_REG_XMM0+k,int.from_bytes(bytes([k+1])*16,'little'))
    trail=[];fault=[]
    u.hook_add(UC_HOOK_BLOCK,lambda uc,va,sz,ud:trail.append(va))
    def failed(uc,access,addr,*_):
        fault.append(addr)
        return False
    u.hook_add(UC_HOOK_MEM_INVALID,failed)
    end=END
    try:u.emu_start(fn,end,count=7 if fn==0x5b7dbf else 1000000)
    except UcError:
        if not invalid:raise
    stop=u.reg_read(reg.UC_X86_REG_EIP)
    assert (invalid and fault) or stop==end or (fn==0x5b7dbf and stop in (0x5b7dd1,0x5b7dd8)),(hex(fn),hex(stop))
    key=f'{fn:x}-{n}-{seed}-{int(dirty)}-{int(invalid)}'
    # Each case has a compact shared zero page layout. Keep full memory comparison via SHA-256.
    init=[[a,buffer[a:a+256].hex()] for a in range(0,N,256) if any(buffer[a:a+256])]
    expect=hashlib.sha256(u.mem_read(OBJ,N)).hexdigest()
    cases.append(dict(key=key,fn=fn,args=args,init=init,stop=stop,fault=fault,trail=trail,
        registers=[u.reg_read(r) for r in REG],hash=expect,
        xmm=[u.reg_read(reg.UC_X86_REG_XMM0+k).to_bytes(16,'little').hex() for k in range(8)]))
if __name__=='__main__':
    for fn in (0xbc72d0,0xbc6fa0,0xbc6ec0):
        for n in (0,1,3,4,5,17,64,127):
            fixture(fn,n,False,n+1)
            if fn==0xbc72d0:fixture(fn,n,True,n+1)
    for fn in (0x4085d0,0x417500):
        for seed in range(8):fixture(fn,seed=seed)
        fixture(fn,invalid=True)
    for seed in range(24):fixture(0x408860,seed=seed+1)
    for n in (5,17,127):
        for seed in (501,502,503):fixture(0xbc72d0,n,seed=seed)
    for seed in range(5):fixture(0x5b7dbf,seed=seed)
    fixture(0xbc72d0,invalid=True)
    (OUT/'cases.json').write_text(json.dumps(cases))
    print('Unicorn',unicorn.__version__,len(cases),'reference cases')
