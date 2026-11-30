"""Independent box-filter and sentinel propagation checks."""
import sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1]);h,w=12,16;y,x=np.indices((h,w),dtype=np.float32)
source=np.stack([x/w,y/h,(x+3*y)%13/13,np.ones_like(x)],-1)
for k,(factor,lw,lh) in enumerate([(2,8,6),(4,4,3),(3,4,3),(4,4,3),(4,4,3),(4,5,3),(2,8,6),(4,4,3)]):
    low=np.fromfile(root/f'down-{k}.f16',dtype='<f2').reshape(lh,lw,4).astype('f4')
    raw=np.fromfile(root/f'raw-{k}.f16',dtype='<f2').reshape(lh,lw,4).astype('f4')
    assert np.isfinite(low).all() and np.isfinite(raw).all()
    if 2<=k<=5:
        np.testing.assert_array_equal(low,np.broadcast_to([-1,-1,-1,0],low.shape))
        np.testing.assert_array_equal(raw,0)
        continue
    expected=source.reshape(lh,factor,lw,factor,4).mean((1,3))
    invalid=np.zeros((lh,lw),bool)
    if k>=6:
        invalid[5//factor,5//factor]=True
        invalid[10//factor,14//factor]=True
    expected[invalid]=[-1,-1,-1,0]
    np.testing.assert_allclose(low,expected,atol=(.001 if factor==4 else .0005),rtol=0)
    pad=np.pad(invalid,1,mode='edge')
    reject=np.logical_or.reduce([pad[j:j+lh,i:i+lw] for j in range(3) for i in range(3)])
    np.testing.assert_array_equal(raw[reject],0)
    np.testing.assert_array_equal(raw[...,3],(~reject).astype('f4'))
    assert (~reject).any() and np.max(np.abs(raw[~reject,:3]))<=.15004
print('downsample_cases_verified=8')
