"""Independent continuous-area reference for odd native render dimensions."""
import sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1]);h,w=13,17;y,x=np.indices((h,w),dtype=np.float64)
source=np.stack([x/w,y/h,(x+3*y)%13/13,np.ones_like(x)],-1)
def weights(n,m):
    src=np.arange(n)[None,:];a=np.arange(m)[:,None]*n/m;b=a+n/m
    overlap=np.maximum(0,np.minimum(b,src+1)-np.maximum(a,src))
    np.testing.assert_allclose(overlap.sum(1),n/m)
    np.testing.assert_allclose(overlap.sum(0),1)
    return overlap/(n/m)
for k,(lw,lh) in enumerate([(9,7),(5,4),(5,4),(5,4),(5,4),(4,4),(9,7),(5,4)]):
    low=np.fromfile(root/f'down-{k}.f16',dtype='<f2').reshape(lh,lw,4).astype('f4')
    raw=np.fromfile(root/f'raw-{k}.f16',dtype='<f2').reshape(lh,lw,4).astype('f4')
    assert np.isfinite(low).all() and np.isfinite(raw).all()
    if 2<=k<=5:
        np.testing.assert_array_equal(low,np.broadcast_to([-1,-1,-1,0],low.shape))
        np.testing.assert_array_equal(raw,0)
        continue
    wy,wx=weights(h,lh),weights(w,lw)
    expected=np.einsum('iy,yxc,jx->ijc',wy,source,wx)
    invalid=np.zeros((lh,lw),bool)
    if k>=6:
        for sy,sx in [(5,5),(10,14)]:
            invalid|=(wy[:,sy,None]>1e-12)&(wx[None,:,sx]>1e-12)
    expected[invalid]=[-1,-1,-1,0]
    np.testing.assert_allclose(low,expected,atol=.0005,rtol=0)
    pad=np.pad(invalid,1,mode='edge')
    reject=np.logical_or.reduce([pad[j:j+lh,i:i+lw] for j in range(3) for i in range(3)])
    np.testing.assert_array_equal(raw[reject],0)
    np.testing.assert_array_equal(raw[...,3],(~reject).astype('f4'))
    assert (~reject).any() and np.max(np.abs(raw[~reject,:3]))<=.15004
# Actual observed odd dimensions; coverage for all texels, not a GPU timing test.
for w,h,lw,lh in [(853,533,214,134),(853,533,427,267)]:
    weights(w,lw);weights(h,lh)
print('area_cases_verified=8; native-size coverage verified')
