import sys
from pathlib import Path
import numpy as np
p=Path(sys.argv[1])
a=[np.fromfile(p/f'ffx-present-{i}.rgba8',dtype=np.uint8).reshape(-1,4) for i in range(6)]
base=a[4]
for v in a[:4]:
    np.testing.assert_array_equal(v,a[0])
    np.testing.assert_array_equal(v[:,3],base[:,3])
    assert np.any(v[:,:3]!=base[:,:3])
np.testing.assert_array_equal(a[4],a[5])
print('ffx_present_pair_output_and_fail_closed_verified=1')

for i in range(2):
    v=np.fromfile(p/f'ffx-present-async-{i}.rgba8',dtype=np.uint8).reshape(-1,4)
    np.testing.assert_array_equal(v,a[0])
print('ffx_async_pair_byte_exact=2')
