"""Isolated presentation scRGB readback checks, not HDR display validation."""
import sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
w,h=64,48
src=np.empty((h,w,4),dtype=np.float32)
src[:,:,:]=[.375,.625,1.25,.5]
src[:,32:,:3]=[2,3,4]
src[36:,:,:3]=[16,16,16]
src[44:,:8,:3]=[-.25,1,2]
src[44:,8:16,:3]=0
expected=src.astype(np.float16).astype(np.float32)
outputs=[]
for i in range(5):
    out=np.fromfile(root/f'scrgb{i}-out.f16',dtype='<f2').reshape(h,w,4).astype(np.float32)
    assert np.isfinite(out).all()
    np.testing.assert_array_equal(out[:,:,3],expected[:,:,3])
    if i in (1,2,3):
        np.testing.assert_array_equal(out,expected)
    else:
        np.testing.assert_array_equal(out[36:],expected[36:])
        np.testing.assert_array_equal(out[:35,31:33],expected[:35,31:33])
        rgb=src[:36,:,:3]
        ratio=out[:36,:,:3]/rgb
        assert ratio.min()>=.959 and ratio.max()<=1.041
        assert np.ptp(ratio,axis=-1).max()<.002
        assert np.max(out[:36,:,:3])>1
        assert np.count_nonzero(out[:30,:,:3]!=expected[:30,:,:3])>0
    queued=np.fromfile(root/f'scrgb{i}-queue.f16',dtype='<f2').reshape(h,w,4).astype(np.float32)
    np.testing.assert_array_equal(queued,out,err_msg=f'queue copyback case {i}')
    outputs.append(out)
assert np.all(np.abs(outputs[4]-expected)<=np.abs(outputs[0]-expected)+.004)
print("scrgb_presentation_cases_verified=5 highlight_and_signed_bypass=1")
