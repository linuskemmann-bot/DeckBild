"""Verify the independently compiled native path produces the same output."""
import sys
from pathlib import Path
import numpy as np
a,b=map(Path,sys.argv[1:])
files=sorted(p.name for p in a.glob('*.f16'))
assert len(files)==77,len(files)
assert files==sorted(p.name for p in b.glob('*.f16'))
for name in files:
    np.testing.assert_array_equal(np.fromfile(a/name,dtype='<f2'),np.fromfile(b/name,dtype='<f2'),err_msg=name)
print('native_ffx_parity_images='+str(len(files)))
