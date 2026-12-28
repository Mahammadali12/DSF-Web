"""Bracket the measured Wine loop in wall time for the external visibility trace.
Clock reads, formatting and writes stay outside both measurement intervals."""
from pathlib import Path
p=Path('bench.inc')
s=p.read_text()
assert 'CLOCK ' not in s
s=s.replace('void BenchLoop(FrameFn tick){','''void API GetSystemTimeAsFileTime(Q*);
void BenchLoop(FrameFn tick){
    Q a,b;''').replace('    t0=cpu();','    GetSystemTimeAsFileTime(&a);\n    t0=cpu();').replace(
    '    if(inspect && (checked', '''    GetSystemTimeAsFileTime(&b);
    put(GetStdHandle(-11),"CLOCK ",6);
    print(a>>32);print((U)a);print(b>>32);print((U)b);
    put(GetStdHandle(-11),"\\n",1);
    if(inspect && (checked''')
p.write_text(s)
with open('kernel32.def','a') as f:f.write('GetSystemTimeAsFileTime@4\n')
