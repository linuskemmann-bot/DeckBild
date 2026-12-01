"""Byte-identical actual output required; never relax to a visual tolerance."""
import sys
from pathlib import Path
a,b=map(Path,sys.argv[1:])
count=0
for suffix in ('.f16','.u32'):
    for i in range(8):
        for kind in ('actual','off','denied'):
            name=f'{kind}-{i}'+suffix
            x=(a/name).read_bytes();y=(b/name).read_bytes()
            assert x==y,(name,len(x),len(y))
            count+=1
assert count==48
print('hdr_direct_tile_reference_byte_exact='+str(count))
