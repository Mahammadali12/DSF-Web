"""Each rejected encoding gets a fresh process. Check the actual trap signal."""
import resource,signal,subprocess as sp
from modes import cmd,call,words
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
tests={f'PC01-{cw:04x}':call('switch87',cw) for cw in (0x17f,0x57f,0x97f,0xd7f)}
for cw in words:
    for i in range(6):
        tests[f'unmask-{cw:04x}-{i}']=call('switch87',cw^(1<<i))
for label,m,e in [('pseudo',1<<63,0),('unnormal',1,1),('pseudo-inf',0,32767),
                  ('snan',0x8008000000000000,32767),('payload',0xc000000000000001,32767)]:
    tests[label]=call('extload',m,e)
for target in ('native','wasm'):
    for label,probe in tests.items():
        p=sp.run(cmd(target),input=call('reset87',0x27f)+probe,text=True,capture_output=True)
        if target=='native':assert p.returncode==-signal.SIGILL,(label,p)
        else:assert p.returncode and 'RuntimeError: unreachable' in p.stderr,(label,p)
    print(target,len(tests),'expected traps verified, reserved PC',4,'unmasked',72,'tbyte',5)
