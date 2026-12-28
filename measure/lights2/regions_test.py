from pathlib import Path
import sys
sys.path.insert(0,'measure/full')
import fast
def decoded(raw):
    return {i.ip:i for i in fast.Decoder(32,bytes.fromhex(raw))}
leaf='d9 44 24 04 d9 1c 24 c3'
for raw in ('da 04 24','de 7c 24 16','d9 e1','db d2','d9 28','db e3'):
    mixed=decoded(leaf+' '+raw)
    assert not fast.observable(mixed.values())
    assert fast.eligible(mixed,list(mixed)[:-1]) and not fast.eligible(mixed,list(mixed))
for reader in ('df e0','dd 38','d9 30','dd 30','0f ae 00','0f ae 20','9b','db e2'):
    assert fast.observable(decoded(leaf+' '+reader).values())
s=''.join(f.read_text() for f in Path('.bench/lights2-regions/fast').glob('code*.c'))
n=s.count('if(!c->top && !t->x87_busy)')
assert n and all(s.count(f'if(c->fcw=={cw}u)return relaxed{cw}_')==n for cw in [127,639])
print('mixed bodies, control changes, status escapes and',n,'guarded leaf pairs passed')
