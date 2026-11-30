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
for k,(lw,lh) in enumerate([(9,7),(5,4),(5,4),(5,4),(4,4),(5,4),(5,4),(5,4)]):
    low=np.fromfile(root/f'case{k}-low.f16',dtype='<f2').reshape(lh,lw,4).astype('f4')
    raw=np.fromfile(root/f'case{k}-raw.f16',dtype='<f2').reshape(lh,lw,4).astype('f4')
    out=np.fromfile(root/f'case{k}-out.f16',dtype='<f2').reshape(h,w,4).astype('f4')
    full=np.concatenate([source,(.25+.5*x/w)[...,None]],axis=-1).astype('f4')
    if k==5:full[5,5,0]=np.nan;full[10,14,1]=1.25
    mask=(x>=2)&(x+2<w)&(y>=2)&(y+2<h)
    padded_mask=np.pad(mask,1,mode='edge')
    target=full.copy()
    strength=0 if k==6 else .35 if k==7 else 1
    if k not in (2,3,4,6):
        for iy in range(h):
            for ix in range(w):
                src=full[iy,ix,:3]
                if not mask[iy,ix] or not np.isfinite(src).all() or (src<0).any() or (src>1).any():continue
                gate=np.clip((padded_mask[iy:iy+3,ix:ix+3].sum()-4)/5,0,1)
                uv=(np.array([ix,iy])+.5)*np.array([lw/w,lh/h])-.5
                b=np.floor(uv).astype(int);f=uv-b;acc=np.zeros(3);total=0.
                for dy in (0,1):
                    for dx in (0,1):
                        jx,jy=np.clip(b+[dx,dy],[0,0],[lw-1,lh-1])
                        c=low[jy,jx,:3];r=raw[jy,jx]
                        if r[3]!=1 or not np.isfinite(r[:3]).all() or (np.abs(r[:3])>.15004).any() or not np.isfinite(c).all() or (c<0).any() or (c>1).any():continue
                        weight=(f[0] if dx else 1-f[0])*(f[1] if dy else 1-f[1])*np.exp(-np.sum((src-c)**2)/.0128)
                        acc+=r[:3]*weight;total+=weight
                if total>1e-8:target[iy,ix,:3]=np.clip(src+acc/total*np.clip(total/.25,0,1)*gate*strength,0,1)
    np.testing.assert_allclose(out,target,atol=.001,rtol=0,equal_nan=True)
    np.testing.assert_allclose(out[~mask],full[~mask],atol=.0005,rtol=0,equal_nan=True)
    np.testing.assert_allclose(out[...,3],full[...,3],atol=.0005,rtol=0)
    if k in (0,1,7):assert np.max(np.abs(out[...,:3]-full[...,:3]))>.001
    print(f'case={k} composite_max_error={np.nanmax(np.abs(out-target)):.8f}')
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
print('d3d12_warp_cases_verified=8')
