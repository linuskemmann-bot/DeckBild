"""CPU-only simulation of fused Vulkan residual, not shader execution."""
import numpy as np
import json

def reference(a, depth_k, depth_b, mix_k, mix_b, d):
    h,w,n=a.shape
    pad=np.pad(a,((d,d),(d,d),(0,0)))
    v=np.broadcast_to(depth_b,a.shape).copy()
    for y in range(3):
        for x in range(3):
            v+=pad[y*d:y*d+h,x*d:x*d+w]*depth_k[:,y,x]
    v=np.maximum(v,np.float32(0))
    m=np.broadcast_to(mix_b,a.shape).copy()
    for j in range(n):m+=v[...,j,None]*mix_k[:,j]
    return a+m

def fused(a, depth_k, depth_b, mix_k, mix_b, d, rng):
    h,w,n=a.shape
    assert n==16
    lp=h*w
    groups=(lp+7)//8
    order=rng.permutation(groups)
    old=a.reshape(lp,n)
    out=np.full_like(old,np.nan)
    # Batch independently scheduled workgroups; no writes to the input plane.
    for start in range(0,groups,1024):
        ids=(order[start:start+1024,None]*8+np.arange(8)).reshape(-1)
        live=ids<lp
        p=ids[live];y=p//w;x=p%w
        v=np.broadcast_to(depth_b,(p.size,n)).copy()
        for dy in range(-1,2):
            for dx in range(-1,2):
                yy=y+dy*d;xx=x+dx*d
                valid=(yy>=0)&(yy<h)&(xx>=0)&(xx<w)
                v[valid]+=a[yy[valid],xx[valid]]*depth_k[:,dy+1,dx+1]
        # All 128 lanes initialize shared storage before mix, including tail lanes.
        shared=np.zeros((ids.size,n),dtype='f4')
        shared[live]=np.maximum(v,np.float32(0))
        m=np.broadcast_to(mix_b,(p.size,n)).copy()
        for j in range(n):m+=shared[live,j,None]*mix_k[:,j]
        out[p]=old[p]+m
    assert np.isfinite(out).all()
    return out.reshape(h,w,n)

def main():
    rng=np.random.default_rng(20261202)
    rows=[]
    for h,w in ((1,1),(2,5),(12,16),(32,50),(80,128),(400,640)):
        a=rng.uniform(-1,1,(h,w,16)).astype('f4')
        ref=a.copy();opt=a.copy()
        for d in (1,4):
            ks=[rng.uniform(-.3,.3,s).astype('f4') for s in ((16,3,3),(16,),(16,16),(16,))]
            ref=reference(ref,*ks,d)
            opt=fused(opt,*ks,d,rng)
            assert np.array_equal(ref,opt),(h,w,d,float(np.max(np.abs(ref-opt))))
        rows.append({'low_shape':[h,w],'two_block_exact_values':h*w*16*2,'tail_lanes':((h*w+7)//8*8-h*w)*16})
    print(json.dumps({'cpu_only':True,'synthetic_weights':True,'cases':rows,'exact_values':sum(x['two_block_exact_values'] for x in rows),'max_abs_error':0.0},indent=2))
if __name__=='__main__':main()
