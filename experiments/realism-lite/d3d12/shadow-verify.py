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
    preview=np.fromfile(root/f'{name}-shadow-preview.f16',dtype='<f2').astype('f4').reshape(13,17,4)
    finite=np.isfinite(src[...,:3]).all(-1)&(src[...,:3]>=0).all(-1)&(src[...,:3]<=1).all(-1)
    np.testing.assert_allclose(preview[...,3],src[...,3],atol=.0005,rtol=0)
    np.testing.assert_allclose(preview[~finite],src[~finite],atol=.001,rtol=0,equal_nan=True)
    assert np.isfinite(preview[finite]).all()
    assert np.max(np.abs(preview[finite,:3]-src[finite,:3]))<=.015
    # Compare independently calculated guided luminance preview.
    low=np.fromfile(root/f'{name}-shadow-low.f16',dtype='<f2').astype('f4').reshape(4,5,4)
    raw=np.fromfile(root/f'{name}-shadow-raw.f16',dtype='<f2').astype('f4').reshape(4,5,4)
    target=src.copy()
    lum=np.array([.2126,.7152,.0722])
    for iy in range(13):
        for ix in range(17):
            c=src[iy,ix,:3]
            if not finite[iy,ix]:continue
            neighbors=src[max(0,iy-1):iy+2,max(0,ix-1):ix+2,:3]
            if not np.isfinite(neighbors).all() or (neighbors<0).any() or (neighbors>1).any():continue
            edge=np.max(np.abs(neighbors-c));y=c@lum
            gate=np.clip((.18-edge)/.12,0,1)*np.clip((y-.015)/.06,0,1)*np.clip((.98-y)/.08,0,1)
            uv=(np.array([ix,iy])+.5)*np.array([5/17,4/13])-.5;b=np.floor(uv).astype(int);f=uv-b
            acc=np.zeros(3);total=0.
            for j in (0,1):
                for i in (0,1):
                    qx,qy=np.clip(b+[i,j],[0,0],[4,3]);q=low[qy,qx,:3];rr=raw[qy,qx]
                    if rr[3]!=1 or (q<0).any() or (q>1).any() or (np.abs(rr[:3])>.15004).any():continue
                    wt=(f[0] if i else 1-f[0])*(f[1] if j else 1-f[1])*np.exp(-np.sum((c-q)**2)/.0128)
                    total+=wt;acc+=wt*rr[:3]
            if total>1e-8 and gate>0:
                gain=1+np.clip((acc/total)@lum/max(y,.015),-.04,.04)*gate*np.clip(total/.25,0,1)*.35
                gain=min(gain,1/max(c.max(),.0001))
                target[iy,ix,:3]=c*gain
    np.testing.assert_allclose(preview,target,atol=.0006,rtol=0,equal_nan=True)
    print(f'{name} preview_max_delta={np.max(np.abs(preview[finite,:3]-src[finite,:3])):.7f}')
    # Exact original bytes verified separately in GPU harness before readback.
print('shadow_cases_verified='+str(len(files)))
