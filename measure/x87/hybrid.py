"""Build and compare the reference and hybrid extended-precision kernels."""
import subprocess as sp
from toolchain import common, wasm, ws, sdk, d

out = d / 'hybrid'
out.mkdir(exist_ok=True, parents=True)
for variant in ('reference', 'hybrid'):
    obj = out / (variant + '.o')
    flags = ['-DDSF_REFERENCE_87'] if variant == 'reference' else []
    sp.run([*wasm, *common, *flags, '-c', 'measure/x87/hybrid.c', '-o', obj], check=True)
    sp.run([sdk / 'bin/wasm-ld', '--no-entry', '--export=exercise', '--threads=2', obj,
            '-L' + str(ws / 'lib/wasm32-emscripten'), '-lc-mt', '-lclang_rt.builtins-mt',
            '-o', obj.with_suffix('.wasm')], check=True)
sp.run(['node', 'measure/x87/hybrid.mjs', out], check=True)
