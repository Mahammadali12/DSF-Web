"""Assemble the local evidence view. No traces or images are staged."""
from pathlib import Path
import html,subprocess
from PIL import Image

root=Path('.bench')
def block(text):
    return '<pre>'+html.escape(text)+'</pre>'
def command(*args):
    return block('$ '+' '.join(args)+'\n'+subprocess.check_output(args,text=True))
page=['''<!doctype html><meta charset="utf-8"><title>Driver SF measurements</title>
<style>body{margin:3em auto;max-width:1100px;padding:0 1em;color:#182637;font:16px/1.5 system-ui}pre{background:#eff3f7;overflow:auto;padding:1em}img{width:100%}a{color:#155698}figure{margin:0}section{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}</style>
<h1>Driver SF measurements</h1>
<a href="#perf">Complete native perf logs</a> · <a href="#cpu">Threads</a> · <a href="#diff">Unstaged diff</a>
<h2>Stage 1 · Frame 5400</h2><section>''']
def picture(label,path):
    return f'<figure><a href="{path}"><img src="{path}" alt="{label}"></a><figcaption>{label}</figcaption></figure>'
Image.open(root/'capture/shot-5400.ppm').save(root/'capture/native.png')
for label,path in [('Native','capture/native.png'),('WebGL2','gl1/5400.png'),('WebGPU','gpu3/5400.png')]:
    page.append(picture(label,path))
page.append('</section>')
for name in ('gl1','gpu3'):
    page.append(command('python3','measure/replay/check.py','capture',name))
    page.append(f'<a href="{name}/result.json">Raw frame samples · {name}</a>')
page.append('<h2>Fresh driving runs · Frame 2750</h2><section>')
for name in ('drive1','drive2','drive3'):
    page.append(picture(name,name+'/drive.png'))
page.append('</section>')
page.append(command('python3','measure/report.py','drive1','drive2','drive3'))
page.append(command('python3','measure/report.py','off'))
page.append('<h2>Commands</h2>')
for chunk in Path('PORT_STATUS.md').read_text().split('```sh\n')[1:]:
    page.append(block(chunk.split('```')[0]))
page.append('<h2 id="perf">Complete native perf logs</h2>')
for name in ('drive1','drive2','drive3','off','cpu','waits','offcpu'):
    lines=(root/name/'run.log').read_text().splitlines()
    page.append(f'<h3><a href="{name}/run.log">{name}</a> · <a href="{name}/frames.tsv">All frames</a></h3>')
    page.append(block('\n'.join([lines[0]]+[l for l in lines if l.startswith(('[gl]','[perf]'))])))
page.append('<h2 id="cpu">CPU per thread</h2>')
for name in ('cpu','waits','offcpu'):
    page.append(f'<h3>{name} · <a href="{name}/addresses">Address counts</a></h3>')
    page.append(block('\n'.join(l for l in (root/name/'run.log').read_text().splitlines() if l.startswith(('game ','renderer ','[wait]','[ perf record')))))
page.append('<h2 id="diff">Unstaged lift.py diff</h2>')
page.append(command('git','diff','--','driver-wasm-port/tools/lift.py'))
(root/'evidence.html').write_text('\n'.join(page))
