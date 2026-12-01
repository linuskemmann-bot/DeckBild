"""Check exact-format HDR candidate queue. No quality approval implied."""
import sys
from pathlib import Path
import numpy as np
p=Path(sys.argv[1])
def read(n,d):return np.fromfile(p/n,dtype=d).reshape(48,64,-1)
base=read('scrgb1-queue.f16','<f2')
on=read('scrgb0-queue.f16','<f2')
weak=read('scrgb4-queue.f16','<f2')
for i in (2,3):np.testing.assert_array_equal(base,read(f'scrgb{i}-queue.f16','<f2'))
np.testing.assert_array_equal(base[:,:,3],on[:,:,3])
np.testing.assert_array_equal(base[:,:,3],weak[:,:,3])
protected=(base[:,:,:3].max(2)>=12.5)|(base[:,:,:3].min(2)<0)|(base[:,:,:3].max(2)==0)
np.testing.assert_array_equal(on[protected],base[protected])
np.testing.assert_array_equal(weak[protected],base[protected])
mask=base[:,:,:3]>.01
gain=on[:,:,:3].astype('f4')[mask]/base[:,:,:3].astype('f4')[mask]
assert np.isfinite(gain).all() and np.max(np.abs(gain-1))<=.0815
assert np.any(on!=base)
print('hdr_fixture_scrgb_exact_bypass=1 alpha=1 highlights=1 gain_bound=1')
if (p/'pq10-skipped.txt').exists():
    print('hdr_fixture_pq10_skipped=unsupported')
else:
    def unpack(i):
        a=read(f'pq10-{i}.u32','<u4')[:,:,0]
        return np.stack([a&1023,(a>>10)&1023,(a>>20)&1023,a>>30],-1)
    def decode(v):
        m1,m2,c1,c2,c3=2610/16384,2523/32,3424/4096,2413/128,2392/128
        q=(v.astype('f8')/1023)**(1/m2)
        return 10000*(np.maximum(q-c1,0)/(c2-c3*q))**(1/m1)
    base=unpack(1);on=unpack(0);weak=unpack(4)
    for i in (2,3):np.testing.assert_array_equal(base,unpack(i))
    np.testing.assert_array_equal(base[:,:,3],on[:,:,3])
    np.testing.assert_array_equal(base[:,:,3],weak[:,:,3])
    linear=decode(base[:,:,:3]);corrected=decode(on[:,:,:3])
    protected=(linear.max(2)>=1000)|(linear.max(2)==0)
    np.testing.assert_array_equal(base[protected],on[protected])
    # Include 10-bit PQ quantization in the linear-light bound.
    lo=decode(np.maximum(on[:,:,:3].astype('i4')-1,0))
    hi=decode(np.minimum(on[:,:,:3]+1,1023))
    assert np.all(lo<=linear*1.08+1e-5) and np.all(hi>=linear*.92-1e-5)
    assert np.any(on!=base)
    print('hdr_fixture_pq10_exact_bypass=1 alpha=1 highlights=1 gain_bound=1')
