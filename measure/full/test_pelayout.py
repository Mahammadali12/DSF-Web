from types import SimpleNamespace as NS
from struct import pack
from pelayout import layout

def sample():
    data = bytearray(512)
    data += pack('<I',14)+b'.longname\0'
    sec = NS(Name=b'/4',VirtualAddress=4096,PointerToRawData=0,SizeOfRawData=512,
             Misc_VirtualSize=512,Characteristics=0xe0000000)
    dirs = [NS(Size=0) for i in range(16)]
    dirs[5]=NS(Size=12,VirtualAddress=4096)
    dirs[9]=NS(Size=24,VirtualAddress=4112)
    v = 0x401000
    data[:12] = pack('<IIHH',4096,12,0x3040,0)
    data[16:40] = pack('<6I',v+80,v+84,v+48,v+64,12,0)
    data[64:76] = pack('<3I',v+144,v+128,0)
    return NS(FILE_HEADER=NS(NumberOfSymbols=0,PointerToSymbolTable=512),
        OPTIONAL_HEADER=NS(ImageBase=v-4096,DATA_DIRECTORY=dirs),sections=[sec],
        __data__=data,get_section_by_rva=lambda r:sec if 4096<=r<4608 else None,
        get_data=lambda r,n:data[r-4096:r-4096+n])

plan=layout(sample())
assert plan['highlow']==1 and plan['tls']['callbacks']==[0x401090,0x401080]
assert plan['tls']['size']==4 and plan['tls']['zero']==12
for corrupt in (lambda p:setattr(p.FILE_HEADER,'NumberOfSymbols',1),
                lambda p:setattr(p.sections[0],'Name',b'.short'),
                lambda p:p.__data__.__setitem__(9,0x50),
                lambda p:p.__data__.__setitem__(67,0xff),
                lambda p:setattr(p.sections[0],'Characteristics',0x60000000)):
    p=sample()
    corrupt(p)
    try:layout(p)
    except ValueError:continue
    raise AssertionError("accepted malformed input")
print("COFF names, preferred-base relocations, TLS template and ordered callbacks, 5 rejection cases passed")
