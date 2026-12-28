"""Stripped PE32 at preferred VA. Loader obligations are distinct from discovery."""
from struct import unpack_from, iter_unpack


def check_strings(pe):
    header = pe.FILE_HEADER
    if header.NumberOfSymbols:
        raise ValueError("COFF symbols forbidden")
    pos = header.PointerToSymbolTable
    if not pos:
        return
    # GNU strip can retain a COFF string table just for long section names.
    # Accept only the strings actually referenced by section header offsets.
    data = pe.__data__
    if pos < max(s.PointerToRawData+s.SizeOfRawData for s in pe.sections) or pos+4 > len(data):
        raise ValueError("invalid string table offset")
    size, = unpack_from('<I', data, pos)
    if size < 4 or pos+size != len(data):
        raise ValueError("unexpected overlay or truncated COFF string table")
    offsets = set()
    for s in pe.sections:
        name = s.Name.rstrip(b'\0')
        if name.startswith(b'/') and name[1:].isdigit():
            offsets.add(int(name[1:]))
    cursor = 4
    while cursor < size:
        if cursor not in offsets:
            raise ValueError("orphan COFF string")
        offsets.remove(cursor)
        stop = data.find(b'\0', pos+cursor, pos+size)
        if stop < 0:
            raise ValueError("unterminated COFF section name")
        cursor = stop+1-pos
    if offsets:
        raise ValueError("invalid long section name")


def layout(pe):
    check_strings(pe)
    h = pe.OPTIONAL_HEADER
    if any(h.DATA_DIRECTORY[i].Size for i in (0,6,13)):
        raise ValueError("exports, debug and delay imports forbidden")
    base = h.ImageBase
    plan = dict(base=base, highlow=0, tls=None)
    def mapped(va, size, required=0):
        s = pe.get_section_by_rva(va-base)
        if (not s or size < 0 or va+size > base+s.VirtualAddress+s.Misc_VirtualSize
                or required and not s.Characteristics & required):
            raise ValueError(f"invalid mapped range {va:#x}+{size}")
        return s
    def read(va, size):
        s = mapped(va, size)
        if va-base+size > s.VirtualAddress+s.SizeOfRawData:
            raise ValueError("truncated raw data")
        return pe.get_data(va-base, size)
    reloc = h.DATA_DIRECTORY[5]
    if reloc.Size:
        # There is no rebasing. Validate each record without using fixups as
        # function labels. HIGHLOW bytes already contain the preferred VA.
        data = read(base+reloc.VirtualAddress, reloc.Size)
        pos = 0
        while pos < len(data):
            page, length = unpack_from('<II', data, pos)
            if page & 4095 or length < 8 or length % 4 or pos+length > len(data):
                raise ValueError("bad relocation block")
            for entry, in iter_unpack('<H', data[pos+8:pos+length]):
                if not entry >> 12:
                    continue
                if entry >> 12 != 3:
                    raise ValueError("unsupported relocation type")
                mapped(base+page+(entry & 4095), 4)
                plan['highlow'] += 1
            pos += length
    tls = h.DATA_DIRECTORY[9]
    if tls.Size:
        if tls.Size != 24:
            raise ValueError("unsupported PE32 TLS directory")
        start, end, index, table, zero, flags = unpack_from('<6I',read(base+tls.VirtualAddress,24))
        if end != start:
            read(start, end-start)
        mapped(index,4,0x80000000)
        callbacks = []
        if table:
            while True:
                fn, = unpack_from('<I',read(table+4*len(callbacks),4))
                if not fn:
                    break
                mapped(fn,1,0x20000000)
                callbacks.append(fn)
        plan['tls'] = dict(template=start, size=end-start, zero=zero, index=index,
                           callbacks=callbacks, characteristics=flags)
    return plan
