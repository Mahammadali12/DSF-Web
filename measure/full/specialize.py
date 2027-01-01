"""Opt in to guarded leaf replacements after fusion and before compilation."""
import hashlib
from pathlib import Path
import sys

target = Path('.bench/4b') / sys.argv[1]
if hashlib.sha256(Path('Driver.exe').read_bytes()).hexdigest() != 'c79987b0548f7130337c3f295c8fe269e120ceddad55c1159e6f5cbc6aa26616':
    raise ValueError('Unverified guest image')
unit = target / 'code0001.c'
table = target / 'table.c'
prefix = '#include "runtime.h"\n'
source = unit.read_text()
implementation = table.read_text()
if '#include "leaves.h"' in implementation or not implementation.startswith('#define X87_IMPLEMENTATION\n' + prefix):
    raise ValueError('Expected a fresh fused translation')
for address, func in [(0x4085d0, 'blend4'), (0x40b110, 'polynomial'), (0x40b1c0, 'inverseRoots')]:
    entry = f'static inline int body{address}(Thread*restrict t){{'
    if source.count(entry) != 1:
        raise ValueError(f'Unrecognized entry {address:x}')
    source = source.replace(entry, entry + f'if({func}(t))return RETURNED;')
    source = source.replace(prefix, prefix + f'int {func}(Thread*);\n', 1)
unit.write_text(source)
table.write_text(implementation.replace(prefix, prefix+'#include "leaves.h"\n', 1))
print('Specialized 4085d0, 40b110, 40b1c0')
