"""Verify the independently compiled native path produces the same output."""
import sys
from pathlib import Path
import numpy as np
a,b=map(Path,sys.argv[1:])
files=sorted(p.name for p in a.glob('*.f16'))
assert len(files)==88,len(files)
assert files==sorted(p.name for p in b.glob('*.f16'))
for name in files:
    np.testing.assert_array_equal(np.fromfile(a/name,dtype='<f2'),np.fromfile(b/name,dtype='<f2'),err_msg=name)
pq=sorted(p.name for p in a.glob('pq*-out.f32'))
assert len(pq)==9 and pq==sorted(p.name for p in b.glob('pq*-out.f32'))
for name in pq:
    np.testing.assert_array_equal(np.fromfile(a/name,dtype='<f4'),np.fromfile(b/name,dtype='<f4'),err_msg=name)
packed=sorted(p.name for p in a.glob('pq10-*.u32'))
assert packed==sorted(p.name for p in b.glob('pq10-*.u32'))
assert len(packed)==5 or (not packed and (a/'pq10-skipped.txt').exists() and (b/'pq10-skipped.txt').exists())
for name in packed:
    np.testing.assert_array_equal(np.fromfile(a/name,dtype='<u4'),np.fromfile(b/name,dtype='<u4'),err_msg=name)
print('native_ffx_parity_images='+str(len(files)+len(pq)+len(packed)))
