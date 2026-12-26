"""Separate directly measured shim CPU from the unresolved remainder."""
import re, sys
from pathlib import Path
d=Path('.bench')/sys.argv[1]
log=(d/'run.log').read_text()
main=re.search(r"'game': (\d+)",log)[1]
total=int(re.search(r'game '+main+r' peloader (\d+) ns',log)[1])
frames=int(re.search(r"'END': '(\d+)'",log)[1])-int(re.search(r"'BEGIN': '(\d+)'",log)[1])
api=0
for name,pc,count,hi,lo in re.findall(r'\[wait\] (\w+) (\w+) calls=(\d+) ns64=(\w+) (\w+)',log):
    ns=(int(hi,16)<<32)+int(lo,16)
    api+=ns
    print(name,pc,count,'calls',ns,'ns',f'{ns/1e6/frames:.6f} ms/frame')
print(f'leader {main} total {total/1e6/frames:.6f} measured wait APIs {api/1e6/frames:.6f} unclassified {(total-api)/1e6/frames:.6f} ms/frame')
