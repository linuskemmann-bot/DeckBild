"""Independent CPU oracle for D3D12 area + neural compute dispatch."""
import sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1]);weights=np.fromfile(sys.argv[2],dtype='<f4')
assert weights.shape==(375,)
h,w=13,17;y,x=np.indices((h,w),dtype=np.float64)
source=np.stack([x/w,y/h,(x+3*y)%13/13],-1)
def weights_axis(n,m):
    src=np.arange(n)[None,:];a=np.arange(m)[:,None]*n/m;b=a+n/m
    overlap=np.maximum(0,np.minimum(b,src+1)-np.maximum(a,src))
    return overlap/(n/m)
for k,(lw,lh) in enumerate([(9,7),(5,4),(5,4),(5,4),(4,4),(5,4)]):
    low=np.fromfile(root/f'case{k}-low.f16',dtype='<f2').reshape(lh,lw,4).astype('f4')
    raw=np.fromfile(root/f'case{k}-raw.f16',dtype='<f2').reshape(lh,lw,4).astype('f4')
    for name,value in [('low',low),('raw',raw)]:
        if not np.isfinite(value).all():
            bad=np.argwhere(~np.isfinite(value));raise AssertionError(f'case={k} stage={name} nonfinite_count={len(bad)} first={bad[:6].tolist()} pixel={value[tuple(bad[0][:2])].tolist()}')
    if 2<=k<=4:
        np.testing.assert_array_equal(low,np.broadcast_to([-1,-1,-1,0],low.shape))
        np.testing.assert_array_equal(raw,0)
        continue
    wy,wx=weights_axis(h,lh),weights_axis(w,lw)
    expected=np.ones_like(low);expected[...,:3]=np.einsum('iy,yxc,jx->ijc',wy,source,wx)
    invalid=np.zeros((lh,lw),bool)
    if k==5:
        for sy,sx in [(5,5),(10,14)]:invalid|=(wy[:,sy,None]>1e-12)&(wx[None,:,sx]>1e-12)
    expected[invalid]=[-1,-1,-1,0]
    np.testing.assert_allclose(low,expected,rtol=0,atol=.0005)
    padded=np.pad(low[...,:3],((1,1),(1,1),(0,0)),mode='edge')
    rejected=np.pad(invalid,1,mode='edge')
    oracle=np.zeros_like(raw)
    for iy in range(lh):
        for ix in range(lw):
            if rejected[iy:iy+3,ix:ix+3].any():continue
            f=padded[iy:iy+3,ix:ix+3].reshape(-1)-.5
            hidden=np.maximum(weights[:324].reshape(12,27)@f+weights[324:336],0)
            oracle[iy,ix,:3]=np.clip(weights[336:372].reshape(3,12)@hidden+weights[372:375],-.15,.15)
            oracle[iy,ix,3]=1
    np.testing.assert_allclose(raw,oracle,rtol=0,atol=.00013)
    np.testing.assert_array_equal(raw[...,3],oracle[...,3])
    assert (oracle[...,3]==1).any()
    print(f'case={k} residual_max_error={np.max(np.abs(raw-oracle)):.8f}')
print('d3d12_warp_cases_verified=6')
