"""Read the pinned PE32 build. All addresses exposed to callers are guest VAs."""
import hashlib, struct, json, re, ast
from pathlib import Path
import pefile
from iced_x86 import Decoder
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'driver-wasm-port/build'
OUT.mkdir(exist_ok=True)
SHA='c79987b0548f7130337c3f295c8fe269e120ceddad55c1159e6f5cbc6aa26616'
EXE=ROOT/'Driver.exe'
data=EXE.read_bytes()
if hashlib.sha256(data).hexdigest()!=SHA:
    raise ValueError('Unsupported Driver.exe build')
pe=pefile.PE(data=data)
opt=pe.OPTIONAL_HEADER
base=opt.ImageBase
entry=base+opt.AddressOfEntryPoint
image=pe.get_memory_mapped_image().ljust(opt.SizeOfImage,b'\0')
text=pe.sections[0]
lo=base+text.VirtualAddress
hi=lo+text.Misc_VirtualSize
def read(addr,n=4):
    if not base<=addr<=base+len(image)-n: raise ValueError(hex(addr))
    return image[addr-base:addr-base+n]
def word(addr):
    return struct.unpack_from('<I',image,addr-base)[0]
def decode(addr,n=512):
    return Decoder(32,read(addr,min(n,hi-addr)),ip=addr)
def imports():
    for d in pe.DIRECTORY_ENTRY_IMPORT:
        for i in d.imports:
            yield i.address,d.dll.decode(),i.name.decode() if i.name else '#'+str(i.ordinal)
def metadata():
    tls=pe.DIRECTORY_ENTRY_TLS.struct
    callbacks=[]
    ptr=tls.AddressOfCallBacks
    while ptr and word(ptr):
        callbacks.append(word(ptr))
        ptr+=4
    return dict(hash=SHA,machine=pe.FILE_HEADER.Machine,subsystem=opt.Subsystem,base=base,entry=entry,
        stackReserve=opt.SizeOfStackReserve,stackCommit=opt.SizeOfStackCommit,heapReserve=opt.SizeOfHeapReserve,
        size=len(image),headers=opt.SizeOfHeaders,relocsStripped=bool(pe.FILE_HEADER.Characteristics&1),
        dllFlags=opt.DllCharacteristics,sections=[dict(name=s.Name.rstrip(b'\0').decode(),start=base+s.VirtualAddress,
        end=base+s.VirtualAddress+s.Misc_VirtualSize,offset=s.PointerToRawData,fileSize=s.SizeOfRawData,
        permissions=''.join(ch for ch,bit in zip('rwx',(30,31,29)) if s.Characteristics>>bit&1)) for s in pe.sections],
        directories={d.name:[d.VirtualAddress,d.Size] for d in opt.DATA_DIRECTORY},
        tls=dict(start=tls.StartAddressOfRawData,end=tls.EndAddressOfRawData,index=tls.AddressOfIndex,
                 extra=tls.SizeOfZeroFill,callbacks=callbacks),
        exports=[dict(name=s.name.decode() if s.name else None,ordinal=s.ordinal,va=base+s.address,
                      forwarder=s.forwarder.decode() if s.forwarder else None) for s in pe.DIRECTORY_ENTRY_EXPORT.symbols],
        imports=[dict(slot=slot,dll=dll,name=name) for slot,dll,name in imports()])
