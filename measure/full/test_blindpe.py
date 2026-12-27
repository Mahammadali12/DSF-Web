"""Synthetic decodes with independent code bases and import slot locations."""
from types import SimpleNamespace as NS
from struct import pack
from blindpe import discover

def fixture(raw,image,slot):
    h=NS(ImageBase=image,AddressOfEntryPoint=4096,Magic=267,DATA_DIRECTORY=[NS(Size=0)]*16)
    pe=NS(OPTIONAL_HEADER=h,FILE_HEADER=NS(Machine=332,NumberOfSymbols=0,PointerToSymbolTable=0),
          sections=[NS(Characteristics=0x20000000,VirtualAddress=4096,
                       get_data=lambda:raw,Misc_VirtualSize=len(raw))],
          DIRECTORY_ENTRY_IMPORT=[NS(imports=[NS(address=slot)])])
    return discover(pe)

for image,slot in [(0x500000,0x504018),(0x710000,0x720024)]:
    start=image+4096
    jmp=b'\xff\x25'+pack('<I',slot)
    second=b'\x53\x31\xc0\x5b\xc3'
    for lead in (b'',b'\x50\x58',b'\x50\x58'*5):
        a=lead+jmp
        (base,data,marks,spans),why=fixture(a.ljust(16,b'\x90')+second,image,slot)
        assert spans=={start:[(start,start+len(a))],start+16:[(start+16,start+21)]}
        assert why[start+16]=={'aligned-after-import-tail'}
    for a in (b'\xff\xe0', b'\xff\x25'+pack('<I',slot+4),
              b'\xff\x24\x85'+pack('<I',slot), b'\x64'+jmp,
              b'\x75\x0e'+jmp,b'\x75\x09'+jmp):
        _,why=fixture(a.ljust(16,b'\x90')+second,image,slot)
        assert set(why)=={start},a.hex()
print('two bases, 6 disjoint span checks and 12 negative cases passed')
