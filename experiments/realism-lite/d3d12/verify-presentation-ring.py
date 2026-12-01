import sys
from pathlib import Path
import numpy as np
p=Path(sys.argv[1])
a,b,c=[np.fromfile(p/n,dtype=np.uint8).reshape(96,128,4) for n in ('ring-a.rgba8','ring-b.rgba8','ring-reused.rgba8')]
np.testing.assert_array_equal(a,b)
np.testing.assert_array_equal(a,c)
x=np.arange(128)[None,:]
base=np.broadcast_to(np.stack([np.where(x<64,42,168),np.where(x<64,91,122),np.where(x<64,151,61),x%255],-1),(96,128,4)).astype('u1')
np.testing.assert_array_equal(a[:,:,3],base[:,:,3])
assert np.any(a[:,:,:3]!=base[:,:,:3])
print('presentation_ring_two_output_and_reuse_byte_exact=1')
