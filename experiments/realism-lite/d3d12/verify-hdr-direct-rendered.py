"""Compare exact direct HDR shader output on rendered EXR inputs.
This is GPU/CPU parity on already-seen validation scenes, not a holdout.
"""
import argparse,runpy
from pathlib import Path
import numpy as np
HERE=Path(__file__).parent
H=runpy.run_path(str(HERE/'../teacher/verify-hdr-direct-holdout.py'))
D=H['D']
Q=runpy.run_path(str(HERE/'../teacher/pq-direct-reference.py'))
def prepare(model,scenes,out):
    out.mkdir(exist_ok=True,parents=True)
    m,params=H['candidate'](model)
    pairs=D['pairs'](scenes,'hdr-expanded',(3613,3733))
    i=0
    for x,y,mask,idx in pairs:
      h,w=x.shape[:2];assert (h,w)==(240,384)
      for exp in (.5,1.,2.,4.):
        # Actual source is FP16; use exact stored values for CPU reference.
        src=(x*exp).astype('f2').astype('f4')
        a=D['prepare']((src,y*exp,mask,idx),1.,'axial')
        result=H['correction'](a,params)
        alpha=np.tile(np.linspace(.25,.75,w,dtype='f4'),h).astype('f2').astype('f4')[:,None]
        np.concatenate([a['src'],alpha],1).astype('<f2').tofile(out/f'source-{i}.f16')
        np.concatenate([result,alpha],1).astype('<f2').tofile(out/f'expected-{i}.f16')
        (a['gate']==0).tofile(out/f'protected-{i}.bool')
        pq=Q['quantize'](np.maximum((x*exp)@Q['MI'].T,0))
        result,protected,_=Q['render'](pq,params)
        alpha2=np.broadcast_to(np.arange(w,dtype='u4')%4,(h,w))
        Q['pack'](pq,alpha2).tofile(out/f'source-{i}.u32')
        Q['pack'](result,alpha2).tofile(out/f'expected-{i}.u32')
        protected.tofile(out/f'protected-pq-{i}.bool')
        i+=1
    assert i==8
def verify(out):
    for i in range(8):
      def load(n):return np.fromfile(out/f'{n}-{i}.f16',dtype='<f2').reshape(-1,4)
      src=load('source');actual=load('actual');expected=load('expected')
      protected=np.fromfile(out/f'protected-{i}.bool',dtype=bool)
      np.testing.assert_array_equal(src,load('off'))
      np.testing.assert_array_equal(src,load('denied'))
      np.testing.assert_array_equal(src[:,3],actual[:,3])
      np.testing.assert_array_equal(src[protected],actual[protected])
      # Scale absolute error by linear light; tolerate FP16 output rounding,
      # but not a materially different gain, wrong model or identity output.
      err=np.abs(actual[:,:3].astype('f4')-expected[:,:3].astype('f4'))
      tolerance=.00025+.002*np.abs(src[:,:3].astype('f4'))
      assert np.all(err<=tolerance),(i,float((err/tolerance).max()))
      assert np.any(actual!=src)
      valid=src[:,:3]>.01
      gain=actual[:,:3].astype('f4')[valid]/src[:,:3].astype('f4')[valid]
      assert np.max(np.abs(gain-1))<=.1215
      print(f'hdr_direct_rendered_case={i} max_linear_error={float(err.max())} protected={int(protected.sum())} exact_off=1')
      src=np.fromfile(out/f'source-{i}.u32',dtype='<u4')
      actual=np.fromfile(out/f'actual-{i}.u32',dtype='<u4')
      expected=np.fromfile(out/f'expected-{i}.u32',dtype='<u4')
      np.testing.assert_array_equal(src,np.fromfile(out/f'off-{i}.u32',dtype='<u4'))
      np.testing.assert_array_equal(src,np.fromfile(out/f'denied-{i}.u32',dtype='<u4'))
      np.testing.assert_array_equal(src>>30,actual>>30)
      protected=np.fromfile(out/f'protected-pq-{i}.bool',dtype=bool)
      np.testing.assert_array_equal(src[protected],actual[protected])
      err=np.abs(Q['unpack'](actual).astype('i4')-Q['unpack'](expected).astype('i4'))
      assert err.max()<=2,(i,int(err.max()))
      assert np.any(actual!=src)
      print(f'hdr_direct_pq_rendered_case={i} max_10bit_code_error={int(err.max())} protected={int(protected.sum())} exact_off=1')
    print('hdr_direct_rendered_reference_verified=8 pq_rendered_reference_verified=8')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','verify']);p.add_argument('output',type=Path);p.add_argument('--model',type=Path);p.add_argument('--scenes',type=Path);a=p.parse_args()
    prepare(a.model,a.scenes,a.output) if a.mode=='prepare' else verify(a.output)
