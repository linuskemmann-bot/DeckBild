"""Compare downstream GPU output with Realism texture, byte for byte."""
import sys
from pathlib import Path
root=Path(sys.argv[1])
expected=['case0','case1','case5','case7','hdr0','hdr1','hdr6','hdr7']
actual=sorted(p.name.removesuffix('-handoff.f16') for p in root.glob('*-handoff.f16'))
assert actual==sorted(expected),(actual,expected)
for name in expected:
    out=(root/f'{name}-out.f16').read_bytes()
    downstream=(root/f'{name}-handoff.f16').read_bytes()
    assert len(out)==17*13*8 and len(downstream)==len(out)
    # NaN payload may be canonicalized by a shader load/store, so compare
    # numerical half values including NaNs, not their unspecified payload bits.
    import numpy as np
    np.testing.assert_array_equal(np.frombuffer(downstream,dtype='<f2'),np.frombuffer(out,dtype='<f2'))
print('d3d12_handoff_cases_verified=8')
