"""Independent area-coverage oracle and temporal history rejection fixtures."""
import sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1]);h,w=13,17;y,x=np.indices((h,w),dtype=np.float64)
base=np.stack([2+.001*x,2.1+.001*y,np.full_like(x,2),np.full_like(x,-1)],-1)
def weights(n,m):
    src=np.arange(n)[None,:];a=np.arange(m)[:,None]*n/m;b=a+n/m
    overlap=np.maximum(0,np.minimum(b,src+1)-np.maximum(a,src))
    return overlap/(n/m)
for k,(lw,lh) in enumerate([(9,7)]+[(5,4)]*6+[(4,4)]):
    out=np.fromfile(root/f'geo-{k}.f32',dtype='<f4').reshape(lh,lw,4)
    assert np.isfinite(out).all()
    if k>=5:
        np.testing.assert_array_equal(out,0);continue
    data=base.copy()
    if k==2:data[:,8:,:2]+=4
    if k==3:data[:,8:,2]=-3
    if k==4:data[5,5,0]=np.nan;data[10,14,1]=0
    data[...,2]*=lw/w;data[...,3]*=lh/h
    wy,wx=weights(h,lh),weights(w,lw)
    expected=np.zeros_like(out);reject=0
    for iy in range(lh):
        for ix in range(lw):
            weight=wy[iy,:,None]*wx[ix,None,:]
            mask=weight>1e-12
            g=data[mask]
            if not np.isfinite(g).all() or (g[:,:2]<=0).any():
                reject+=1;continue
            span=np.ptp(g,axis=0)
            if (span[:2]>np.maximum(.02,.015*g[:,:2].min(axis=0))).any() or (span[2:]>.5).any():
                reject+=1;continue
            expected[iy,ix]=(g*weight[mask,None]).sum(axis=0)/weight[mask].sum()
    np.testing.assert_allclose(out,expected,rtol=0,atol=2e-6)
    if 2<=k<=4:assert 0<reject<lw*lh
    else:assert reject==0
    print(f'case={k} accepted={lw*lh-reject} rejected={reject}')
print('geometry_cases_verified=8')
