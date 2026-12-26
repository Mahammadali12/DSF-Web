"""Sample the build tree. Include RSS of parent, concurrent tools and children."""
from pathlib import Path
import sys,time,subprocess,psutil
with open(sys.argv[1],'w') as f:
    p=subprocess.Popen(sys.argv[2:])
    proc=psutil.Process(p.pid)
    maximum=0
    while p.poll() is None:
        rss=0
        try:
            for child in [proc,*proc.children(recursive=True)]:
                try:rss+=child.memory_info().rss
                except psutil.NoSuchProcess:pass
        except psutil.NoSuchProcess:pass
        maximum=max(maximum,rss)
        time.sleep(.02)
    print('tree peak KiB',maximum//1024,file=f)
    sys.exit(p.returncode)
