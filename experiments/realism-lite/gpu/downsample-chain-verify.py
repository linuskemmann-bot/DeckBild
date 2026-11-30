"""Independent CPU readback check for two integrated Vulkan frames."""
import argparse
from pathlib import Path
import numpy as np
W,H,LW,LH=28,20,7,5
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('fixture',type=Path);p.add_argument('model',type=Path);a=p.parse_args()
    def read(name,h,w,fmt):
        return np.fromfile(a.fixture/name,dtype=fmt).reshape(h,w,4).astype(np.float32)
    mask=read('mask.f32',H,W,'<f4')[...,0]>=.5
    weights=np.fromfile(a.model,dtype='<f4');assert weights.shape==(375,)
    padmask=np.pad(mask,1,mode='edge')
    past=None
    for frame in range(2):
        full=read(f'full{frame}.f32',H,W,'<f4')
        expected_low=full[...,:3].reshape(LH,4,LW,4,3).mean((1,3))
        color=read(f'chain-low{frame}.f16',LH,LW,'<f2')
        np.testing.assert_allclose(color[...,:3],expected_low,atol=.0005,rtol=0)
        np.testing.assert_array_equal(color[...,3],1)
        raw=read(f'chain-raw{frame}.f16',LH,LW,'<f2');hist=read(f'chain-history{frame}.f16',LH,LW,'<f2');out=read(f'chain-out{frame}.f16',H,W,'<f2')
        for v in (raw,hist,out):assert np.isfinite(v).all()
        pad=np.pad(color[...,:3],((1,1),(1,1),(0,0)),mode='edge')
        expected=np.ones_like(raw)
        for y in range(LH):
            for x in range(LW):
                f=pad[y:y+3,x:x+3].reshape(-1)-.5
                hidden=np.maximum(weights[:324].reshape(12,27)@f+weights[324:336],0)
                expected[y,x,:3]=np.clip(weights[336:372].reshape(3,12)@hidden+weights[372:375],-.15,.15)
        np.testing.assert_allclose(raw,expected,atol=.00013,rtol=0)
        np.testing.assert_array_equal(raw[...,3],1)
        reference=raw.copy()
        if frame:
            for y in range(LH):
                for x in range(LW):
                    if (y,x)==(2,3):continue # expected previous depth is 5, history depth is 2
                    h=past[y,x,:3].copy()
                    if (y,x)==(2,2):h=(h+past[y,x+1,:3])*.5
                    c=raw[y,x,:3]
                    neighborhood=raw[max(0,y-1):min(LH,y+2),max(0,x-1):min(LW,x+2),:3]
                    bounded=np.clip(h,neighborhood.min((0,1))-.005,neighborhood.max((0,1))+.005)
                    alpha=.65*np.maximum(0,1-np.abs(h-c)/.08)
                    reference[y,x,:3]=np.clip(c+(bounded-c)*alpha,-.15,.15)
        np.testing.assert_allclose(hist,reference,atol=.00013,rtol=0)
        np.testing.assert_array_equal(hist[...,3],1)
        if not frame:np.testing.assert_array_equal(hist,raw)
        else:
            np.testing.assert_array_equal(hist[2,3],raw[2,3])
            assert np.max(np.abs(hist-raw))>0.00005,'no actual history contribution'
        target=full.copy()
        for y in range(H):
            for x in range(W):
                if not mask[y,x]:continue
                n=padmask[y:y+3,x:x+3].sum();gate=np.clip((n-4)/5,0,1)
                uv=(np.array([x,y])+.5)*np.array([LW/W,LH/H])-.5;base=np.floor(uv).astype(int);f=uv-base
                acc=np.zeros(3);linear=np.zeros(3);mixed=np.zeros(3);total=0.
                for dy in (0,1):
                    for dx in (0,1):
                        ix,iy=np.clip(base+[dx,dy],[0,0],[LW-1,LH-1]);w=(f[0] if dx else 1-f[0])*(f[1] if dy else 1-f[1])
                        c=color[iy,ix,:3];r=hist[iy,ix,:3];linear+=w*r;mixed+=w*c
                        w*=np.exp(-np.sum((full[y,x,:3]-c)**2)/.0128);acc+=w*r;total+=w
                if n==9 and np.sum((full[y,x,:3]-mixed)**2)<=.0025:delta=linear
                else:delta=(acc/total if total>1e-8 else 0)*np.clip(total/.25,0,1)
                target[y,x,:3]=np.clip(full[y,x,:3]+gate*delta,0,1)
        np.testing.assert_allclose(out,target,atol=.001,rtol=0)
        np.testing.assert_allclose(out[~mask],full[~mask],atol=.0005,rtol=0)
        np.testing.assert_allclose(out[...,3],full[...,3],atol=.0005,rtol=0)
        print(f'frame={frame} inference_max={np.max(np.abs(raw-expected)):.8f} history_max={np.max(np.abs(hist-reference)):.8f} output_max={np.max(np.abs(out-target)):.8f} history_contribution_max={np.max(np.abs(hist-raw)):.8f}')
        past=hist
    print('downsample_chain_verified=2')
if __name__=='__main__':main()
