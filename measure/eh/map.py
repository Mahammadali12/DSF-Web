"""Derive registrations, fixture selectors and OS import slots from the same PE and CFG."""
from pathlib import Path
import pefile, struct, csv, collections, re, bisect
from iced_x86 import Decoder, FlowControl as F, Mnemonic as M

root=Path('.bench/4a')
out=Path('.bench/eh')
out.mkdir(exist_ok=True)
pe=pefile.PE('Driver.exe')
base=pe.OPTIONAL_HEADER.ImageBase
image=pe.get_memory_mapped_image()
size=pe.OPTIONAL_HEADER.SizeOfImage
(out/'image').write_bytes(image.ljust(size,b'\0'))
def words(p,n=1):return struct.unpack_from('<%dI'%n,image,p-base)
def decode(p,n=64):return Decoder(32,image[p-base:p-base+n],ip=p)
def rows(name):
    with (root/(name+'.tsv')).open() as f:
        next(f)
        yield from csv.reader(f,delimiter='\t')
def va(x):return f'{x:08x}'
def unique(it):
    x,=set(it)
    return x
def calls(p,n):
    return [i.near_branch_target for i in decode(p,n) if i.flow_control==F.CALL]
def first_call(p):return calls(p,80)[0]
def first_load(p):
    return next(i.memory_displacement for i in decode(p) if base<=i.memory_displacement<base+size)
def hexlist(*v):return ' '.join(map(va,v))
marks=(root/'map.bin').read_bytes()
section,=[s for s in pe.sections if s.Characteristics&0x20000000]
lo=base+section.VirtualAddress
def valid(pc):return lo<=pc<lo+len(marks) and 0<marks[pc-lo]<=15
owners={}
ends={}
for a,b,_,_,own in rows('blocks'):
    owners[int(a,16)]=own
    ends[int(a,16)]=int(b,16)
starts=sorted(owners)
def owner(p):
    b=starts[bisect.bisect_right(starts,p)-1]
    assert p<ends[b] and valid(p)
    return owners[b]
meta={int(y,16):int(x,16) for x,k,y in rows('exception_map') if k=='metadata-load'}
personality=unique(decode(x+5).decode().near_branch_target for x in meta)
ptd=first_call(first_call(personality))
registrations=[]
seen={}
special={}
seh3=[]
seh4=[]
for h,k,site in rows('evidence'):
    if k not in ('seh-push','eh-prolog-candidate'):continue
    pc,handler=int(site,16),int(h,16)
    assert valid(handler)
    if str(decode(handler).decode())=='mov edx,[esp+8]':
        load=next(i.ip for i in decode(handler) if i.ip in meta)
        info=meta[load]
        seen[info]=handler
        kind='C++'
    elif image[pc-base-7:pc-base-5] in (b'\x6a\xff',b'\x6a\xfe') and image[pc-base-5]==104:
        info=words(pc-4)[0]
        kind='SEH3' if image[pc-base-6]==255 else 'SEH4'
        (seh3 if kind=='SEH3' else seh4).append((pc,handler,info))
    elif str(decode(handler).decode())=='mov edi,edi':
        prolog=pc
        continue
    else:
        assert str(decode(handler).decode())=='mov ecx,[esp+4]'
        special[pc]=handler
        kind='local-unwind-guard'
        info=0
    registrations.append((pc,handler,kind,info))
assert set(seen)==set(meta.values())
h3=unique(h for _,h,_ in seh3)
h4=unique(h for _,h,_ in seh4)
assert decode(prolog).decode().immediate32==h4
throwcalls=[]
for s,k,target in rows('edges'):
    if k!='call':continue
    pc=int(s,16)
    if int(target,16)==prolog:
        assert image[pc-base-5]==104
        table=words(pc-4)[0]
        registrations.append((pc,h4,'SEH4-prolog',table))
        seh4.append((pc,h4,table))
# Also account for the CRT translator's dynamically constructed record.
for m in re.finditer(rb'\xc7\x45.([\s\S]{4})',image[:lo-base+len(marks)]):
    pc=base+m.start()
    h=words(pc+3)[0]
    if not valid(pc) or not valid(h):continue
    if image[pc-base:pc-base+96].find(b'\x64\xa3\0\0\0\0')<0:continue
    if str(decode(h).decode())=='mov edi,edi' and first_call(h)==first_call(next(iter(seen.values()))):
        registrations.append((pc,h,'translator-guard',0))
# MSVC extended jmp_buf marker, written on save and compared on restore.
jmp={}
for m in re.finditer(struct.pack('<I',0x56433230),image[:lo-base+len(marks)]):
    pc=m.start()+base
    start=starts[bisect.bisect_right(starts,pc)-1]
    ins=next(i for i in decode(start,ends[start]-start) if i.ip<=pc<i.next_ip)
    jmp[ins.mnemonic]=int(owner(ins.ip),16)
save=jmp[M.MOV]
restore=jmp[M.CMP]
transfer=unique(i.ip for i in decode(restore,190) if i.flow_control==F.INDIRECT_BRANCH)
jumpers=[]
with (out/'jumps.tsv').open('w') as f:
    print('owners\tsite\tkind\ttarget',file=f)
    for s,k,x in rows('edges'):
        dst=int(x,16)
        if dst not in (save,restore):continue
        pc=int(s,16)
        if dst==save:jumpers.append((int(owner(pc),16),decode(pc).decode().next_ip))
        print(owner(pc),s,'setjmp' if dst==save else 'longjmp',x,sep='\t',file=f)
caller,resume=unique(jumpers)
print('CRT caller/save/restore/transfer/resume',hexlist(caller,save,restore,transfer,resume))
entries=set()
with (out/'registrations.tsv').open('w') as f:
    print('owners\tsite\tkind\thandler\tmetadata\tpersonality',file=f)
    for pc,h,k,info in sorted(registrations):
        own=owner(pc)
        entries.update(own.split(','))
        print(own,va(pc),k,va(h),va(info),va(personality if k=='C++' else h),sep='\t',file=f)
print('registration sites',len(registrations),dict(collections.Counter(k for p,h,k,t in registrations)),
      'CFG owners',len(entries),'unowned',int('' in entries),'handlers',len(set(h for p,h,k,t in registrations)))
print('C++ metadata',len(seen),'personality',va(personality),'SEH3/4',hexlist(h3,h4),'CRT thread data',va(ptd))
print('funclets',dict(collections.Counter(k for _,k,_ in rows('exception_map') if k in ('catch','unwind'))))
# Identify the C++ exception helper by its constant exception record.
iat={i.name.decode():i.address for m in pe.DIRECTORY_ENTRY_IMPORT for i in m.imports if i.name}
throws=[]
for s,_,_,_,fn,why in rows('indirect_calls'):
    if why.endswith('!RaiseException'):
        addr=int(fn,16)
        if any(i.mnemonic==M.MOV and str(i).startswith('mov esi,') and i.immediate32>=base
               and i.immediate32<base+size and words(i.immediate32)[0]==0xe06d7363 for i in decode(addr,int(s,16)-addr)):
            throws.append(addr)
throw=unique(throws)
for s,k,x in rows('edges'):
    if int(x,16)!=throw:continue
    pc=int(s,16)
    if image[pc-base-9]==104:throwcalls.append(words(pc-8)[0])
# Select a throw descriptor whose destructor is a vtable store then a
# direct jump to the base destructor. Check its outgoing vtable too.
desc=unique(t for t in throwcalls if image[words(t,2)[1]-base:][:2]==b'\xc7\x01')
destructor=words(desc,2)[1]
base_dtor=list(decode(destructor))[1].near_branch_target
vptr=next(i.immediate32 for i in decode(base_dtor) if str(i).startswith('mov dword ptr [ecx],'))
# A one-state static initializer with observable cleanup of its low bit.
choices=[]
for info,h in seen.items():
    _,n,actions,tries=words(info,4)
    if n!=1 or tries:continue
    prev,action=words(actions,2)
    if not action:continue
    code=list(decode(action))
    if [str(i).split()[0] for i in code[:4]]==['mov','and','mov','ret'] and str(code[1])=='and eax,0FFFFFFFEh':
        flag=code[0].memory_displacement
        assert flag==code[2].memory_displacement and prev==0xffffffff
        for pc,handler,k,_ in registrations:
            if h==handler:
                fn=int(owner(pc),16)
                choices.append((fn,h,action,flag,calls(fn,100)[0]))
inner,thunk,action,flag,callback=unique(choices)
# A page crossing just after try state zero becomes active, before CPUID.
cases=[]
for pc,h,t in seh3:
    fn=int(owner(pc),16)
    _,fi,land=words(t,3)
    if str(decode(fi).decode())!='mov eax,1':continue
    for i in decode(fn,land-fn):
        if i.ip%256==0 and str(i)=='push ebx' and str(decode(i.ip-4).decode())=='mov [ebp-4],edx':
            cases.append((fn,i.ip,fi,land))
outer,inject,filter3,land3=unique(cases)
# Direct SEH4 registration whose filter accepts STATUS_ACCESS_VIOLATION.
cases=[]
for pc,h,t in seh4:
    if pc!=int(owner(pc),16)+12:continue
    _,fi,land=words(t+16,3)
    if fi and any(str(i)=="xor edx,edx" for i in decode(fi,land-fi)) and any(str(i)=='cmp eax,0C0000005h' for i in decode(fi,land-fi)):
        cases.append((int(owner(pc),16),fi,land))
four,filter4,land4=unique(cases)
inject4=first_call(four)
print('SEH3 entry/inject/filter/landing',hexlist(outer,inject,filter3,land3))
print('SEH4 entry/inject/filter/landing',hexlist(four,inject4,filter4,land4))
print('C++ entry/thunk/callback/throw/descriptor/destructor/action/flag',hexlist(inner,thunk,callback,throw,desc,destructor,action,flag))
values=dict(caller=caller,save=save,restore=restore,transfer=transfer,resume=resume,cookie=first_load(four),base=base,size=size,ptd=ptd,personality=personality,throw=throw,desc=desc,destructor=destructor,
            vptr=vptr,inner=inner,thunk=thunk,action=action,flag=flag,callback=callback,outer=outer,inject=inject,
            filter3=filter3,land3=land3,four=four,filter4=filter4,land4=land4,inject4=inject4,h3=h3,h4=h4,
            **{i:iat[i] for i in ('RaiseException','RtlUnwind','VirtualQuery')})
with (out/'binding.h').open('w') as f:
    for name,v in values.items():print(f'#define EH_{name} 0x{v:x}u',file=f)
    print('static const U handlers[]={',file=f)
    for h in sorted(set(h for _,h,_,_ in registrations)):print(f'0x{h:x}u,',file=f)
    print('};',file=f)
