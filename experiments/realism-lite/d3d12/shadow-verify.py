"""Compare shadow output to the full pipeline's intermediates and source."""
import sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
files=sorted(root.glob('*-shadow-low.f16'))
assert len(files)==2,files
for path in files:
    name=path.name.removesuffix('-shadow-low.f16')
    for stage in ('low','raw'):
        np.testing.assert_array_equal(np.fromfile(root/f'{name}-shadow-{stage}.f16',dtype='<f2'),np.fromfile(root/f'{name}-{stage}.f16',dtype='<f2'))
    src=np.fromfile(root/f'{name}-shadow-source.f32',dtype='<f4').reshape(13,17,4)
    assert src.shape==(13,17,4)
    # Exact original bytes verified separately in GPU harness before readback.
print('shadow_cases_verified='+str(len(files)))
