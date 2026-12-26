#!/bin/bash
set -euxo pipefail
bash measure/build.sh
cp measure/path/events.inc .bench/src/native-port
cd .bench/src/native-port
python3 - <<'PY'
from pathlib import Path
import re
p=Path('peloader.c')
s=p.read_text().replace('#include "draw.inc"','#include "events.inc"\n#include "draw.inc"')
s=s.replace('frame_number++;flip();','''frame_number++;
    if(frame_number==2600)live=1;
    note(1,frame_number,0,0);flip();note(2,frame_number,0,0);
    if(frame_number==2830)live=0;
    if(frame_number==2840)dump_notes();''')
for name,code in [('WaitForSingleObject','10,h,ms'),('Sleep','12,ms,0'),('SwitchToThread','14,0,0'),
                  ('SetEvent','16,h,0'),('ReleaseSemaphore','18,h,n'),('ResetEvent','20,h,0')]:
    s,n=re.subn(r'EXPORT\('+name+r',.*?\)\(.*?\)\{',lambda m:m[0]+'TRACE('+code+');',s,count=1)
    assert n
s=s.replace('if(n==1) return WaitForSingleObject(h[0],ms);','if(n==1) return WaitForSingleObject(h[0],ms);TRACE(22,h[0],n);')
s=s.replace('while(__sync_lock_test_and_set(&cs->LockCount,2)!=0){','TRACE(24,c,cs->OwningThread);while(__sync_lock_test_and_set(&cs->LockCount,2)!=0){')
s=s.replace('sys_futex(&cs->LockCount,FUTEX_WAKE,1,0,0,0);','note(26,(u32)c,0,0);sys_futex(&cs->LockCount,FUTEX_WAKE,1,0,0,0);')
p.write_text(s)
p=Path('draw.inc')
s=p.read_text().replace('long sent=sys_write(1,p,n);','note(30,n,0,0);long sent=sys_write(1,p,n);note(31,n,0,sent);')
s=s.replace('long got=sys_read(1,(u8*)&next+i,sizeof(next)-i);','note(32,frame_number,0,0);long got=sys_read(1,(u8*)&next+i,sizeof(next)-i);note(33,frame_number,0,got);')
p.write_text(s)
PY
gcc -m32 -static -nostdlib -ffreestanding -fno-stack-protector -fno-pic -no-pie -fno-builtin -O2 -o peloader peloader.c
