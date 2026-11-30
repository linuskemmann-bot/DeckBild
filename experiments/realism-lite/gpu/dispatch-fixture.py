"""Generate deterministic Vulkan fixture and verify actual readback against NumPy.
Not a gameplay or GPU-performance benchmark.
"""
import argparse
import json
from pathlib import Path
import numpy as np

W,H,LW,LH=19,13,7,5

def fixture(path):
    path.mkdir(exist_ok=False)
    y,x=np.mgrid[:H,:W]
    full=np.stack([.12+.6*x/(W-1),.18+.5*y/(H-1),.2+.5*((x+y)%7)/6,.25+.7*x/(W-1)],-1).astype('<f4')
    low=np.empty((LH,LW,4),dtype='<f4')
    for j in range(LH):
        for i in range(LW):
            low[j,i]=full[int(j*H/LH):int((j+1)*H/LH),int(i*W/LW):int((i+1)*W/LW)].mean((0,1))
    mask=np.zeros_like(full);mask[2:11,3:16,0]=1;mask[5:7,7:9,0]=0
    for name,value in [('full',full),('low',low),('mask',mask)]:value.tofile(path/(name+'.f32'))

def verify(path,model,fast=False,hybrid=False):
    def read(name,h,w,fmt):
        return np.fromfile(path/name,dtype=fmt).reshape(h,w,4).astype(np.float32)
    full=read('full.f32',H,W,'<f4');low=read('low.f32',LH,LW,'<f4');mask=read('mask.f32',H,W,'<f4')[...,0]>=.5
    w=np.fromfile(model,dtype='<f4');assert w.shape==(375,)
    expected=np.ones((LH,LW,4),np.float32)
    padded=np.pad(low[...,:3],((1,1),(1,1),(0,0)),mode='edge')
    for y in range(LH):
        for x in range(LW):
            features=padded[y:y+3,x:x+3].reshape(-1)-.5
            hidden=np.maximum(w[:324].reshape(12,27)@features+w[324:336],0)
            expected[y,x,:3]=np.clip(w[336:372].reshape(3,12)@hidden+w[372:375],-.15,.15)
    actual=read('residual.f16',LH,LW,'<f2')
    assert np.isfinite(actual).all()
    np.testing.assert_array_equal(actual[...,3],1)
    np.testing.assert_allclose(actual,expected,atol=.00013,rtol=0)
    # Quantize intermediate exactly as the shader storage contract specifies.
    expected=expected.astype(np.float16).astype(np.float32)
    summary={'residual_max_abs_error':float(np.max(np.abs(actual-expected))),'pixels_per_composite':W*H,'cases':{}}
    pad=np.pad(mask,1,mode='edge')
    for case in range(5):
        target=full.copy()
        if case<2:
            for y in range(H):
                for x in range(W):
                    if not mask[y,x]:continue
                    gate=1. if case==0 else np.clip((pad[y:y+3,x:x+3].sum()-4)/5,0,1)
                    uv=(np.array([x,y])+.5)*np.array([LW/W,LH/H])-.5
                    base=np.floor(uv).astype(int);f=uv-base
                    total=0.;delta=np.zeros(3);mixed_color=np.zeros(3)
                    linear_delta=np.zeros(3);linear_color=np.zeros(3)
                    for dy in range(2):
                        for dx in range(2):
                            ix,iy=np.clip(base+[dx,dy],[0,0],[LW-1,LH-1])
                            diff=full[y,x,:3]-low[iy,ix,:3]
                            weight=(f[0] if dx else 1-f[0])*(f[1] if dy else 1-f[1])
                            linear_delta+=weight*expected[iy,ix,:3];linear_color+=weight*low[iy,ix,:3]
                            if not fast:weight*=np.exp(-np.dot(diff,diff)/.0128)
                            total+=weight;delta+=weight*expected[iy,ix,:3];mixed_color+=weight*low[iy,ix,:3]
                    confidence=np.clip(total/.25,0,1)
                    if fast:
                        diff=full[y,x,:3]-mixed_color
                        confidence=np.clip(4*np.exp(-np.dot(diff,diff)/.0128),0,1)
                    if hybrid and pad[y:y+3,x:x+3].all() and np.sum((full[y,x,:3]-linear_color)**2)<=.0025:
                        delta=linear_delta;total=1.;confidence=1.
                    target[y,x,:3]=np.clip(full[y,x,:3]+(delta/total if total>1e-8 else 0)*confidence*gate,0,1)
        result=read('out%d.f16'%case,H,W,'<f2')
        rounded=full.astype(np.float16).astype(np.float32)
        assert np.isfinite(result).all()
        # Vulkan FP32->FP16 rounding may vary by one half-float ULP.
        np.testing.assert_allclose(result,target,atol=.001,rtol=0)
        np.testing.assert_allclose(result[...,3],rounded[...,3],atol=.0005,rtol=0)
        np.testing.assert_allclose(result[~mask],rounded[~mask],atol=.0005,rtol=0)
        if case>=2:np.testing.assert_allclose(result,rounded,atol=.0005,rtol=0)
        else:assert np.max(np.abs(result[mask,:3]-rounded[mask,:3]))>.001
        summary['cases'][['hard_mask','boundary_taper','disabled','hdr_not_confirmed','missing_mask'][case]]=float(np.max(np.abs(result-target)))
    print(json.dumps(summary,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['generate','verify']);p.add_argument('fixture',type=Path);p.add_argument('--model',type=Path);p.add_argument('--fast',action='store_true');p.add_argument('--hybrid',action='store_true');a=p.parse_args()
    if a.mode=='generate':fixture(a.fixture)
    else:
        if not a.model:p.error('--model required')
        verify(a.fixture,a.model,a.fast,a.hybrid)
