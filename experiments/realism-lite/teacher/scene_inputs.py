"""Canonical scene input conversion for future native adapters.
The caller must prove conventions and resource ownership before invoking a
GPU implementation. No API name or creation flag alone authorizes execution.
11-channel ABI; all motion in backward pixels, depth in positive meters.
"""
import numpy as np
from dataclasses import dataclass
@dataclass(frozen=True)
class DepthProjection:
    # D3D-style device depth = a + b / positive_view_z; z in meters.
    a:float
    b:float
    near_m:float
    far_m:float|None
def projection(near,far=None,reversed_z=False):
    if not np.isfinite(near) or near<=0 or (far is not None and (not np.isfinite(far) or far<=near)):raise ValueError('invalid frustum')
    if far is None:a,b=1.,-near
    else:a,b=far/(far-near),-far*near/(far-near)
    if reversed_z:a,b=1-a,-b
    return DepthProjection(a,b,near,far)
def decode_depth(raw,p):
    d=np.asarray(raw,dtype='f8')
    if not isinstance(p,DepthProjection) or not np.isfinite([p.a,p.b,p.near_m]).all() or p.b==0 or p.near_m<=0 or (p.far_m is not None and (not np.isfinite(p.far_m) or p.far_m<=p.near_m)):raise ValueError('unverified projection')
    den=d-p.a
    valid=np.isfinite(d)&(d>=0)&(d<=1)&(np.abs(den)>1e-12)
    z=np.zeros(d.shape,'f8');np.divide(p.b,den,out=z,where=valid)
    valid&=np.isfinite(z)&(z>=p.near_m*(1-1e-6))&(z<1e6)
    if p.far_m is not None:valid&=z<=p.far_m*(1+1e-6)
    return np.where(valid,z,0).astype('f4'),valid
def normalize_motion(raw,scale_xy,jitter_delta_xy=(0.,0.)):
    # Caller supplies a *verified signed conversion* to previous-minus-current
    # pixel coordinates; jitter_delta is the additive correction in pixels.
    m=np.asarray(raw,dtype='f4');scale=np.asarray(scale_xy,'f4');jitter=np.asarray(jitter_delta_xy,'f4')
    if m.ndim!=3 or m.shape[-1]!=2 or scale.shape!=(2,) or jitter.shape!=(2,) or not np.isfinite(scale).all() or not np.isfinite(jitter).all() or np.any(scale==0):raise ValueError('unverified motion transform')
    out=m*scale+jitter
    valid=np.isfinite(out).all(-1)&(np.max(np.abs(out),axis=-1)<=16384)
    return np.where(valid[...,None],out,0).astype('f4'),valid
def reproject(previous,previous_depth,previous_valid,depth,valid,motion,motion_valid,*,reset=False,expected_previous_depth=None):
    """Conservative bilinear history; reject if any weighted tap is invalid.
    If no predicted previous depth is available, use current depth and reject
    inconsistent geometry. This is not a full disocclusion solution in 3D.
    """
    h,w=depth.shape
    if previous.shape!=(h,w,3) or previous_depth.shape!=(h,w) or previous_valid.shape!=(h,w) or valid.shape!=(h,w) or motion.shape!=(h,w,2) or motion_valid.shape!=(h,w):raise ValueError('unaligned scene')
    if reset:return np.zeros_like(previous,dtype='f4'),np.zeros((h,w),'?')
    want=depth if expected_previous_depth is None else np.asarray(expected_previous_depth)
    if want.shape!=(h,w):raise ValueError('expected depth dimensions')
    ok=valid&motion_valid&np.isfinite(want)&(want>0)&np.isfinite(motion).all(-1)
    safe=np.where(ok[...,None],motion,0)
    yy,xx=np.indices((h,w),dtype='f4');xx=xx+safe[...,0];yy=yy+safe[...,1]
    bx=np.floor(xx).astype('i4');by=np.floor(yy).astype('i4');fx=xx-bx;fy=yy-by
    acc=np.zeros((h,w,3),'f4')
    for j in (0,1):
        for i in (0,1):
            wt=((fx if i else 1-fx)*(fy if j else 1-fy)).astype('f4')
            x=bx+i;y=by+j;inside=(x>=0)&(x<w)&(y>=0)&(y<h)
            x=np.clip(x,0,w-1);y=np.clip(y,0,h-1)
            c=previous[y,x];pd=previous_depth[y,x]
            tap=inside&previous_valid[y,x]&np.isfinite(pd)&np.isclose(want,pd,rtol=1e-4,atol=2e-3)&np.isfinite(c).all(-1)&(c>=0).all(-1)&(c<=1).all(-1)
            ok&=(wt<=0)|tap
            acc+=np.where(tap[...,None],c,0)*wt[...,None]
    return np.where(ok[...,None],acc,0).astype('f4'),ok
def features(rgb,depth,geometry,motion,motion_valid,previous,previous_depth,previous_valid,*,reset=False,expected_previous_depth=None):
    h,w=depth.shape
    if rgb.shape!=(h,w,3) or not np.isfinite(rgb).all() or np.any((rgb<0)|(rgb>1)):raise ValueError('unverified SDR proxy')
    if geometry.shape!=(h,w) or np.any(geometry&(~np.isfinite(depth)|(depth<=0))):raise ValueError('invalid depth')
    old,mask=reproject(previous,previous_depth,previous_valid,depth,geometry,motion,motion_valid,reset=reset,expected_previous_depth=expected_previous_depth)
    mv=np.where((geometry&motion_valid)[...,None],motion,0)
    if reset:mv=np.zeros_like(mv)
    f=np.concatenate([rgb,np.log1p(np.where(geometry,depth,0))[...,None]/4,mv/np.array([w,h],'f4'),old,mask[...,None],geometry[...,None]],axis=-1).astype('f4')
    if f.shape!=(h,w,11) or not np.isfinite(f).all():raise ValueError('invalid features')
    return f,mask
