"""CPU-only FP32 addressing and RGB composition checks, synthetic arrays, not GPU parity."""
import numpy as np
rng=np.random.default_rng(42)
total=0
for h,w in [(1,1),(3,7),(12,16),(32,50),(400,640)]:
    n=h*w
    active=rng.uniform(-1,1,(n,16)).astype("f4")
    depth=rng.uniform(0,1,(n,16)).astype("f4")
    k=rng.uniform(-.3,.3,(16,16)).astype("f4")
    bias=rng.uniform(-.1,.1,16).astype("f4")
    acc=np.broadcast_to(bias,active.shape).copy()
    for j in range(16):acc+=depth[:,j,None]*k[:,j]
    ref=active+acc;inplace=active.copy()
    for c in rng.permutation(16):
        a=np.full(n,bias[c],dtype="f4")
        for j in range(16):a+=depth[:,j]*k[c,j]
        inplace[:,c]+=a
    assert np.array_equal(ref,inplace)
    total+=ref.size
print("compact_residual_exact_values",total)
rng=np.random.default_rng(42)
total=protected_total=0
for h,w in [(24,32),(65,101),(160,256),(800,1280)]:
    src=rng.uniform(.03,.85,(h,w,3)).astype("f4");src[0]=1;src[1]=0
    valid=np.ones((h,w),bool);valid[:,0]=False
    low=rng.uniform(-.1,.1,(h//2,w//2,3)).astype("f4");lh,lw=low.shape[:2]
    yy,xx=np.indices((h,w),dtype="f4");xx=(xx+.5)*lw/w-.5;yy=(yy+.5)*lh/h-.5
    bx=np.floor(xx).astype("i4");by=np.floor(yy).astype("i4")
    fx=(xx-bx).astype("f4");fy=(yy-by).astype("f4")
    peak=src.max(-1);floor=src.min(-1)
    cap=.1*(.25+.75*np.clip(peak-floor+.1,0,1))
    strength=np.clip((.98-peak)/.12,0,1)*np.clip((peak-.005)/.035,0,1)
    scalar=np.empty_like(src);vec=np.zeros_like(src)
    for j in (0,1):
        for i in (0,1):
            tap=low[np.clip(by+j,0,lh-1),np.clip(bx+i,0,lw-1)]
            vec+=(tap*(fx if i else 1-fx)[...,None])*(fy if j else 1-fy)[...,None]
    for c in range(3):
        v=np.zeros((h,w),"f4")
        for j in (0,1):
            for i in (0,1):
                v+=(low[np.clip(by+j,0,lh-1),np.clip(bx+i,0,lw-1),c]*(fx if i else 1-fx))*(fy if j else 1-fy)
        scalar[...,c]=np.where(valid,np.clip(src[...,c]+np.clip(v,-cap,cap)*strength,0,1),src[...,c])
    out=np.where(valid[...,None],np.clip(src+np.clip(vec,-cap[...,None],cap[...,None])*strength[...,None],0,1),src)
    protected=(~valid)|(peak>=.98)|(peak<=.005)
    assert np.array_equal(out,scalar) and np.array_equal(out[protected],src[protected])
    total+=out.size;protected_total+=int(protected.sum())
print("pixel_compose_exact_values",total,"protected_pixels",protected_total)
