from pathlib import Path
d=Path('.bench/x87')
sysroot=Path('.bench/4b/sys/usr')
common=['-ffp-contract=off','-fno-strict-aliasing','-fno-delete-null-pointer-checks','-fno-math-errno',
        '-fwrapv','-I.bench/mit/runtime','-Imeasure/full','-I'+str(d),'-O2']
native=['clang','-m32','-march=i686','-msse2','-mfpmath=sse','-fno-pie','-isystem',str(sysroot/'include')]
link=['gcc','-m32','-static','-no-pie','-B'+str(sysroot/'lib')+'/','-L'+str(sysroot/'lib')]
sdk=Path('driver-sf-web/boxedwine/runtime/emsdk/upstream')
ws=sdk/'emscripten/cache/sysroot'
wasm=[sdk/'bin/clang','--target=wasm32-unknown-emscripten','--sysroot='+str(ws),
      '-pthread','-matomics','-mbulk-memory','-msimd128']
