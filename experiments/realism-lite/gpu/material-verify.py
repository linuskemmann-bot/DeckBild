"""Readback checks for material protection relative to the unchanged hybrid path."""
import argparse
from pathlib import Path
import numpy as np
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('fixture',type=Path);a=p.parse_args()
 h,w=13,19
 source=np.fromfile(a.fixture/'full.f32',dtype='<f4').reshape(h,w,4)
 base,protected,unconfirmed,wrong,sdr=[np.fromfile(a.fixture/f'material-out{i}.f16',dtype='<f2').reshape(h,w,4).astype('f4') for i in range(5)]
 for o in (base,protected,unconfirmed,wrong,sdr):assert np.isfinite(o).all()
 # The implementation outputs FP16; exact source preservation is up to quantization.
 for name,o in [('unconfirmed',unconfirmed),('wrong dimensions',wrong),('unconfirmed SDR',sdr)]:
    np.testing.assert_allclose(o,source,atol=.0005,rtol=0,err_msg=name)
 values=np.array([0,.1,.2,.3,.4,.5,1,-1,2,np.nan,np.inf],dtype='f4')
 m=values[(np.indices((h,w)).sum(0))%len(values)]
 valid=np.isfinite(m)&(m>=0)&(m<=1)
 safe=np.where(valid,m,1)
 t=np.clip((safe-.1)/.4,0,1);gain=1-t*t*(3-2*t)
 hard=(~valid)|(m>=.5);zero=valid&(m<=.1);soft=valid&(m>.1)&(m<.5)
 assert hard.any() and zero.any() and soft.any()
 np.testing.assert_allclose(protected[hard],source[hard],atol=.0005,rtol=0)
 np.testing.assert_array_equal(protected[zero],base[zero])
 np.testing.assert_array_equal(protected[...,3],base[...,3])
 # Baseline clips source+delta; soft attenuation is applied before clipping.
 # For unsaturated baseline, interpolate its quantized output and source.
 interior=(base[...,:3]>.001)&(base[...,:3]<.999)&soft[...,None]
 expected=source[...,:3]+gain[...,None]*(base[...,:3]-source[...,:3])
 assert interior.any()
 np.testing.assert_allclose(protected[...,:3][interior],expected[interior],atol=.001,rtol=0)
 assert np.max(np.abs(base[zero]-source[zero]))>.001,'no active correction on unprotected sample'
 assert np.max(np.abs(base[hard]-source[hard]))>.001,'no actual protection exercised'
 print(f'material_readback_verified=5 protected_pixels={hard.sum()} unprotected_pixels={zero.sum()} partial_pixels={soft.sum()}')
if __name__=='__main__':main()
