"""Pre-build linear sensitivity, using actual emitted x86 coverage."""
import ast,re,sys
from pathlib import Path
d=Path('.bench/4b')/sys.argv[1]
marks=Path('.bench/4a/map.bin').read_bytes()
all_bytes=sum(n for n in marks if n<=15)
actual=ast.literal_eval((d/'gen.log').read_text().split('TOTAL ')[1].split(' regions')[0])
ratio=all_bytes/actual['guest bytes']
print('guest byte sample',actual['guest bytes'],'of',all_bytes,'percent',100/ratio,'scale',ratio)
def value(f):return float(re.search('elapsed=([0-9.]+)',(d/f).read_text())[1])
for label,num in [('ELF bytes',(d/'probe32').stat().st_size),('Wasm bytes',(d/'probe.wasm').stat().st_size),
                  ('emit seconds',value('gentime')),('dual compile+link seconds',value('compiletime')),
                  ('build tree peak KiB',int((d/'memory').read_text().split()[-1]))]:
    print(label,'sample',num,'linear projection',round(num*ratio,3))
