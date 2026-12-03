"""Frozen CNN reconstruction ablation. Existing depth/validity only.
No material labels, reference image, new weights or corrected-frame history
at inference. Experimental CPU reference, not a released GPU implementation.
"""
import math
import torch
from torch.nn import functional as F

def guided_residual(low,depth,valid,strength,threshold):
    """Bilinear four-tap reconstruction with bounded depth-range confidence.

    Low-grid features use avg_pool2d(...,2,2), so derive matching 2x2
    valid depth intervals. For odd extents use the exact align_corners=False
    interpolation geometry of the original residual decoder. Unknown or
    mixed guides are never treated as trustworthy material/depth evidence.
    A completely rejected neighborhood yields zero additional correction.
    """
    if not math.isfinite(strength) or not 0<=strength<=1 or not math.isfinite(threshold) or threshold<=0:
        raise ValueError("invalid reconstruction parameters")
    if depth.ndim!=4 or depth.shape[1]!=1 or valid.shape!=depth.shape or low.ndim!=4 or low.shape[0]!=depth.shape[0]:
        raise ValueError("invalid reconstruction shape")
    h,w=depth.shape[-2:];lh,lw=low.shape[-2:]
    if (lh,lw)!=(h//2,w//2) or min(lh,lw)<1:raise ValueError("invalid low grid")
    base=F.interpolate(low,size=(h,w),mode="bilinear",align_corners=False)
    if strength==0:return base
    ok=(valid==1)&torch.isfinite(depth)&(depth>=0)
    safe=torch.where(ok,depth,torch.zeros_like(depth))
    pool_ok=F.avg_pool2d(ok.to(depth.dtype),2,2)==1
    lo=-F.max_pool2d(-safe,2,2);hi=F.max_pool2d(safe,2,2)
    # Reject low-grid cells that straddle a strong discontinuity instead of
    # averaging foreground and background depth into a fictitious surface.
    pool_ok=pool_ok&((hi-lo)<=threshold)
    yy=(torch.arange(h,device=low.device,dtype=low.dtype)+.5)*(lh/h)-.5
    xx=(torch.arange(w,device=low.device,dtype=low.dtype)+.5)*(lw/w)-.5
    y0=yy.floor();x0=xx.floor();dy=yy-y0;dx=xx-x0
    total=torch.zeros_like(depth);accum=torch.zeros_like(base)
    for iy,wy in ((0,1-dy),(1,dy)):
        yi=(y0.long()+iy).clamp(0,lh-1)
        for ix,wx in ((0,1-dx),(1,dx)):
            xi=(x0.long()+ix).clamp(0,lw-1)
            lower=lo[:,:,yi[:,None],xi[None,:]]
            upper=hi[:,:,yi[:,None],xi[None,:]]
            # Linear range-distance confidence; no exp or division per tap.
            dist=torch.maximum(lower-safe,safe-upper).clamp_min(0)
            confidence=(1-dist/threshold).clamp(0,1)
            weight=wy[:,None]*wx[None,:]*confidence*pool_ok[:,:,yi[:,None],xi[None,:]]
            v=low[:,:,yi[:,None],xi[None,:]]
            accum=accum+v*weight;total=total+weight
    guided=torch.where(total>1e-6,accum/total.clamp_min(1e-6),torch.zeros_like(accum))
    # Existing invalid-depth behavior is preserved; no synthetic depth.
    return torch.where(ok,base+(guided-base)*strength,base)

class GuidedGuard:
    def __init__(self,model,strength,threshold):
        self.model=model;self.strength=strength;self.threshold=threshold
    def __call__(self,f,x):
        residual=guided_residual(self.model.residual(f),f[:,3:4],f[:,10:11],self.strength,self.threshold)
        # Exact preexisting Guard(m,.1,False) equations.
        peak=x.amax(1,keepdim=True);floor=x.amin(1,keepdim=True)
        a=((.98-peak)/.12).clamp(0,1)*((peak-.005)/.035).clamp(0,1)
        cap=.1*(.25+.75*(peak-floor+.1).clamp(0,1))
        return (x+residual.clamp(-cap,cap)*a*f[:,10:11]).clamp(0,1)
