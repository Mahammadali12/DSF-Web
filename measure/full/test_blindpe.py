"""Synthetic decodes with independent code bases and import slot locations."""
from types import SimpleNamespace as NS
from struct import pack
from blindpe import discover

def fixture(raw,image,slot,extra=()):
    h=NS(ImageBase=image,AddressOfEntryPoint=4096,Magic=267,DATA_DIRECTORY=[NS(Size=0)]*16)
    pe=NS(OPTIONAL_HEADER=h,FILE_HEADER=NS(Machine=332,NumberOfSymbols=0,PointerToSymbolTable=0),
          sections=[NS(Characteristics=0x20000000,VirtualAddress=4096,
                       get_data=lambda:raw,Misc_VirtualSize=len(raw)),*extra],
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

for image,slot in [(0x530000,0x535000),(0x810000,0x830000)]:
    base=image+4096
    # A call names a separate intervening function. The destination is
    # reached only by a tail JMP, never by that call.
    call=b'\xe8'+pack('<i',16-5)
    def branch(prefix,target=32):
        return prefix+b'\xeb'+bytes([target-len(prefix)-2])
    def check(source,expected,middle=b'\xc3',table=False):
        raw=source.ljust(16,b'\x90')+middle.ljust(16,b'\x90')+b'\x31\xc0\xc3'
        extra=[NS(Characteristics=0, get_data=lambda:pack('<I',base+32))] if table else []
        _,why=fixture(raw,image,slot,extra)
        assert (base+32 in why)==expected,(source.hex(),why)
    check(branch(call+b'\x56\x5e'),True)
    check(branch(call+b'\x83\xec\x20\x83\xc4\x20'),True)
    check(branch(call+b'\x56'),False)                 # saved register still live
    check(branch(call+b'\x89\xc4'),False)             # unknown ESP
    check(branch(call+b'\x74\x01\x56'),False)         # depths disagree
    check(branch(call),False,b'\xeb\x0e')             # shared tail
    check(branch(call),False,b'\x40')                 # reachable fall-through
    check(branch(call),False,table=True)             # jump-table case
    check(branch(call+b'\x74\x02')+b'\xff\x24\x85'+pack('<I',slot),False)
    _,why=fixture(branch(b'\x53\x5b',16).ljust(16,b'\x90')+b'\xc3',image,slot)
    assert set(why)=={base}                          # internal aligned jump
print('two bases, 4 direct tails and 16 negative checks passed')
