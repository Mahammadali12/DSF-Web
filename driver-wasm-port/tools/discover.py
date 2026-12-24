"""Learn indirect targets in a paused Node test process. No guest bytecode is interpreted."""
import subprocess,sys,base64
from lift import *
blob=(OUT/'dispatch.bin').read_bytes()
known=set(x[0] for x in struct.iter_unpack('<I',blob))
failures={}
with subprocess.Popen(['node','tests/discover.mjs'],text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
    for line in child.stdout:
        event=json.loads(line)
        pc=int(event['pc'],16)
        print(event['blocks'],hex(pc),event['reason'],flush=True)
        if event['reason']!='Untranslated target' or pc in known or not lo<=pc<hi:
            if pc in failures:print(failures[pc])
            child.stdin.close()
            break
        offset=len(known)+1
        blocks=expand([pc],known,BATCH,failures)
        module=emit(blocks,failures,offset)
        payload=dict(offset=offset,addresses=list(blocks),code=base64.b64encode(module).decode())
        print(json.dumps(payload),file=child.stdin,flush=True)
    if child.wait():sys.exit(child.returncode)
