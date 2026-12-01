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
