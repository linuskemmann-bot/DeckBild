"""Independent HDR numeric readback: scene-linear pre-exposure and gain constraints."""
import sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1]);weights=np.fromfile(sys.argv[2],dtype='<f4')
assert weights.shape==(375,)
h,w,lh,lw=13,17,4,5;y,x=np.indices((h,w),dtype=np.float64)
scene=np.stack([.02+8*x/w,.01+2*y/h,.04+4*((x+3*y)%13)/13,.25+.5*x/w],-1)
scene[6,8,:3]=0
mask=(x>=2)&(x+2<w)&(y>=2)&(y+2<h);pm=np.pad(mask,1,mode='edge')
def axis(n,m):
    src=np.arange(n)[None,:];a=np.arange(m)[:,None]*n/m;b=a+n/m
    return np.maximum(0,np.minimum(b,src+1)-np.maximum(a,src))/(n/m)
wy,wx=axis(h,lh),axis(w,lw)
def encode(a):return np.where(a<=.0031308,12.92*a,1.055*np.maximum(a,0)**(1/2.4)-.055)
def decode(a):return np.where(a<=.04045,a/12.92,((np.maximum(a,0)+.055)/1.055)**2.4)
lum=np.array([.2126,.7152,.0722])
first=None
for k in range(8):
    exp=2 if k==1 else 0 if k==4 else 1
    full=scene.copy();full[...,:3]*=exp or 1
    if k==7:full[5,5,0]=np.nan;full[10,14,1]=-1
    low=np.fromfile(root/f'hdr{k}-low.f16',dtype='<f2').reshape(lh,lw,4).astype('f4')
    raw=np.fromfile(root/f'hdr{k}-raw.f16',dtype='<f2').reshape(lh,lw,4).astype('f4')
    out=np.fromfile(root/f'hdr{k}-out.f16',dtype='<f2').reshape(h,w,4).astype('f4')
    assert np.isfinite(low).all() and np.isfinite(raw).all()
    if k in (2,3,4):
        np.testing.assert_array_equal(low,np.broadcast_to([-1,-1,-1,0],low.shape));np.testing.assert_array_equal(raw,0)
        np.testing.assert_allclose(out,full.astype('f2').astype('f4'),atol=.004,rtol=0);continue
    invalid=~np.isfinite(full[...,:3]).all(-1)|(full[...,:3]<0).any(-1)
    linear=np.where(invalid[...,None],0,full[...,:3]/exp)
    code=encode(linear/(1+linear.max(-1,keepdims=True)))
    expected=np.ones_like(low);expected[...,:3]=np.einsum('iy,yxc,jx->ijc',wy,code,wx)
    rejected=np.einsum('iy,yx,jx->ij',wy,invalid.astype(float),wx)>1e-12
    expected[rejected]=[-1,-1,-1,0]
    np.testing.assert_allclose(low,expected,rtol=0,atol=.0005)
    padded=np.pad(low[...,:3],((1,1),(1,1),(0,0)),mode='edge');bad=np.pad(rejected,1,mode='edge')
    oracle=np.zeros_like(raw)
    for iy in range(lh):
        for ix in range(lw):
            if bad[iy:iy+3,ix:ix+3].any():continue
            f=padded[iy:iy+3,ix:ix+3].reshape(-1)-.5
            z=np.maximum(weights[:324].reshape(12,27)@f+weights[324:336],0)
            oracle[iy,ix,:3]=np.clip(weights[336:372].reshape(3,12)@z+weights[372:375],-.15,.15)
            oracle[iy,ix,3]=1
    np.testing.assert_allclose(raw,oracle,rtol=0,atol=.00013)
    np.testing.assert_array_equal(raw[...,3],oracle[...,3])
    target=full.copy();strength=0 if k==5 else .35 if k==6 else 1
    for iy in range(h):
        for ix in range(w):
            if invalid[iy,ix] or not mask[iy,ix] or strength<=0:continue
            src=full[iy,ix,:3];c=code[iy,ix]
            gate=np.clip((pm[iy:iy+3,ix:ix+3].sum()-4)/5,0,1)
            uv=(np.array([ix,iy])+.5)*np.array([lw/w,lh/h])-.5;b=np.floor(uv).astype(int);f=uv-b
            acc=np.zeros(3);total=0.
            for dy in (0,1):
                for dx in (0,1):
                    jx,jy=np.clip(b+[dx,dy],[0,0],[lw-1,lh-1])
                    q=low[jy,jx,:3];r=raw[jy,jx]
                    if r[3]!=1 or (q<0).any() or (q>1).any():continue
                    ww=(f[0] if dx else 1-f[0])*(f[1] if dy else 1-f[1])*np.exp(-np.sum((c-q)**2)/.0128)
                    total+=ww;acc+=ww*r[:3]
            if total<=1e-8:continue
            delta=acc/total*np.clip(total/.25,0,1)*gate*strength
            old=decode(c)@lum
            if old<.002 or not np.any(delta):continue
            nex=decode(np.clip(c+delta,0,1))@lum
            gain=np.clip(1+np.clip(nex/old-1,-.08,.08)*np.clip(old/.025,0,1)*np.clip((1-old)/.2,0,1),.92,min(1.08,65504/src.max()))
            target[iy,ix,:3]=src*gain
    np.testing.assert_allclose(out,target,atol=.008,rtol=.0007,equal_nan=True)
    np.testing.assert_allclose(out[...,3],full[...,3],atol=.0005,rtol=0)
    np.testing.assert_allclose(out[~mask],full[~mask],atol=.008,rtol=.0007,equal_nan=True)
    np.testing.assert_array_equal(out[6,8,:3],0)
    valid=(~invalid)&(full[...,:3]>0).all(-1)
    gain=out[valid,:3]/full[valid,:3]
    assert gain.min()>=.919 and gain.max()<=1.081
    assert np.max(np.ptp(gain,axis=-1))<.002
    if k==0:
        first=(low.copy(),raw.copy(),out.copy());assert np.max(np.abs(out[...,:3]-full[...,:3]))>.005
    if k==1:
        np.testing.assert_array_equal(low,first[0]);np.testing.assert_array_equal(raw,first[1])
        np.testing.assert_allclose(out[...,:3]/2,first[2][...,:3],atol=.008,rtol=.0007)
    if k==5:np.testing.assert_allclose(out,full,atol=.004,rtol=.0007)
    print(f'hdr_case={k} max_error={np.nanmax(np.abs(out-target)):.7f}')
print('d3d12_hdr_cases_verified=8')
