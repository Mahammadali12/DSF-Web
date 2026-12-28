"""Bind only the GL imports actually present in the PE. WGL uses stdcall."""
from pathlib import Path
import re,pefile
old=Path(__file__).resolve().parent.parent/'lights'/'win'
host=(old/'host.c').read_text()
host=host[host.index('typedef unsigned long long'):]
host=host[:host.index('    rlDrawRenderBatchActive();')]+'    capture();\n'+host[host.index('}\nvoid BenchLoop'):]
Path('bench.inc').write_text('static void capture(void);\n'+host)
libs={'kernel32':(old/'kernel.def').read_text().split('EXPORTS')[1]+'\nLoadLibraryA@4 GetProcAddress@8',
      'gdi32':'ChoosePixelFormat@8 SetPixelFormat@12 SwapBuffers@4',
      'opengl32':'wglCreateContext@4 wglDeleteContext@4 wglMakeCurrent@8 wglGetProcAddress@4',
      'user32':'CreateWindowExA@48 GetDC@4 ReleaseDC@8 DestroyWindow@4 PeekMessageA@20 DispatchMessageA@4'}
for name,syms in libs.items():
    Path(name+'.def').write_text('LIBRARY '+name+'.dll\nEXPORTS\n'+'\n'.join(syms.split())+'\n')
def proto(name):
    header=Path('sys/GLES2/gl2.h').read_text()
    (ret,params),=re.findall(r'^GL_APICALL (.+?)GL_APIENTRY '+name+r' \((.*)\);',header,re.M)
    return ret.strip(),([] if params=='void' else params.split(', '))
if __name__=='__main__':
    pe=pefile.PE('blind/lights.exe')
    symbols={s.name.decode() for dll in pe.DIRECTORY_ENTRY_IMPORT for s in dll.imports}
    gl={x for x in symbols if x.startswith('gl')}
    assert symbols-gl=={'BenchInspect','BenchConfig','BenchLoop','BenchFinish',
                        'PlatformOpen','PlatformSwap','PlatformClose','ExitProcess'}
    print('GL imports',len(gl),'other',sorted(symbols-gl))
    init=[]
    with open('gl.inc','w') as f:
        for name in sorted(gl|{'glReadPixels','glGetError','glGetString'}):
            ret,params=proto(name)
            args=','.join(re.search(r'\w+$',p)[0] for p in params)
            types=', '.join(params) or 'void'
            print(f'static {ret} (__stdcall *p{name})({types});',file=f)
            init.append(f'p{name}=fetch("{name}");')
            if name in gl:
                print(f'__declspec(dllexport) {ret} {name}({types}){{return p{name}({args});}}',file=f)
        print('static void bind_gl(void){\n'+'\n'.join(init)+'\n}',file=f)
