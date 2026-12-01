"""ST 2084 oracle and output safety tests; synthetic residual, not trained PQ model."""
import sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1])
m1,m2,c1,c2,c3=2610/16384,2523/32,3424/4096,2413/128,2392/128
def enc(n):
    v=np.power(np.asarray(n,dtype=np.float64)/10000,m1)
    return np.power((c1+c2*v)/(1+c3*v),m2)
def dec(c):
    p=np.power(np.clip(c,0,1).astype(np.float64),1/m2)
    return 10000*np.power(np.maximum(p-c1,0)/(c2-c3*p),1/m1)
np.testing.assert_allclose(enc([100,1000,10000]),[.5080784215,.7518270962,1],atol=1e-8,rtol=0)
w,h=64,48
src=np.empty((h,w,4),dtype=np.float32)
src[:,:,:3]=enc([80,120,240]);src[:,32:,:3]=enc([300,400,500]);src[36:,:,:3]=enc(1500)
src[44:,:8,:3]=0;src[44:,8:16,0]=1.25;src[:,:,3]=.5
baseline=np.fromfile(root/'pq1-out.f32',dtype='<f4').reshape(h,w,4)
np.testing.assert_allclose(baseline,src,rtol=0,atol=1e-7)
outputs=[]
for i in range(6):
    out=np.fromfile(root/f'pq{i}-out.f32',dtype='<f4').reshape(h,w,4)
    assert np.isfinite(out).all()
    np.testing.assert_array_equal(out[:,:,3],baseline[:,:,3])
    if i in (1,2,3,5):
        np.testing.assert_array_equal(out,baseline)
    else:
        np.testing.assert_array_equal(out[:12],baseline[:12])
        np.testing.assert_array_equal(out[36:],baseline[36:])
        np.testing.assert_array_equal(out[12:35,31:33],baseline[12:35,31:33])
        for sl,expected in [(slice(1,30),1.04),(slice(34,63),1-.04*(1000-500)/600)]:
            ratio=dec(out[13:34,sl,:3])/dec(baseline[13:34,sl,:3])
            if i==4: expected=1+(expected-1)*.35
            np.testing.assert_allclose(ratio,expected,rtol=0,atol=.0002)
    outputs.append(out)
print("pq_presentation_cases_verified=6 st2084_oracle=passed synthetic_residual_only=1")

for i in range(3):
    out=np.fromfile(root/f'pqmodel{i}-out.f32',dtype='<f4').reshape(h,w,4)
    low=np.fromfile(root/f'pqmodel{i}-low.f16',dtype='<f2').reshape(h//4,w//4,4).astype('f4')
    raw=np.fromfile(root/f'pqmodel{i}-raw.f16',dtype='<f2').reshape(h//4,w//4,4).astype('f4')
    assert np.isfinite(out).all() and np.isfinite(low).all() and np.isfinite(raw).all()
    np.testing.assert_array_equal(out[:,:,3],baseline[:,:,3])
    if i==1:
        np.testing.assert_array_equal(out,baseline)
        np.testing.assert_array_equal(raw,0)
        continue
    np.testing.assert_array_equal(out[36:],baseline[36:])
    assert np.max(np.abs(raw[:,:,:3]))>0
    assert np.max(np.abs(raw[:,:,:3]))<=.15004
    ratio=dec(out[:34,:,:3])/dec(baseline[:34,:,:3])
    assert ratio.min()>=.959 and ratio.max()<=1.041
    assert np.max(np.ptp(ratio,axis=-1))<.0005
    assert np.count_nonzero(out[:30,:,:3]!=baseline[:30,:,:3])>0
    if i==0: first=out.copy()
    if i==2: assert np.max(np.abs(out-baseline))<=np.max(np.abs(first-baseline))+.00002
print("pq_model_cases_verified=3 frozen_neural_model=1")

if (root/'pq10-skipped.txt').exists():
    assert not list(root.glob('pq10-*.u32'))
    print("pq10_queue_verification_skipped=typed_uav_store_unsupported")
else:
    def unpack(a):
        return np.stack([(a>>i)&1023 for i in (0,10,20)],axis=-1).astype(np.float64)
    ref=np.fromfile(root/'pq10-1.u32',dtype='<u4').reshape(h,w)
    rgb=unpack(ref)
    expected=np.empty((h,w,3))
    expected[:,:,:]=np.round(enc([80,120,240])*1023)
    expected[:,32:,:]=np.round(enc([300,400,500])*1023)
    expected[36:,:,:]=np.round(enc(1500)*1023)
    expected[44:,:8,:]=0
    expected[44:,8:16,:]=[1023,0,0]
    np.testing.assert_array_equal(rgb,expected)
    for i in range(5):
        out=np.fromfile(root/f'pq10-{i}.u32',dtype='<u4').reshape(h,w)
        np.testing.assert_array_equal(out>>30,ref>>30)
        if i in (1,2,3):
            np.testing.assert_array_equal(out,ref)
        else:
            np.testing.assert_array_equal(out[36:],ref[36:])
            assert np.count_nonzero(out[:30]!=ref[:30])>0
            gain=dec(unpack(out)[:34]/1023)/dec(rgb[:34]/1023)
            assert gain.min()>=.95 and gain.max()<=1.05
            assert np.ptp(gain,axis=-1).max()<.02
    print("pq10_queue_cases_verified=5 exact_alpha_and_bypass=1")
