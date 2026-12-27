"""Straight-line raw x86 test input, split only at RET."""
from pathlib import Path
from iced_x86 import Decoder,FlowControl as F

def read(path):
    data=Path(path).read_bytes()
    base=0x10000
    marks=bytearray(len(data))
    spans={}
    start=base
    for i in Decoder(32,data,ip=base):
        assert not i.is_invalid and i.flow_control in (F.NEXT,F.RETURN)
        marks[i.ip-base]=i.len
        if i.flow_control==F.RETURN:
            spans[start]=[(start,i.next_ip)]
            start=i.next_ip
    assert start==base+len(data)
    return base,data,marks,spans
