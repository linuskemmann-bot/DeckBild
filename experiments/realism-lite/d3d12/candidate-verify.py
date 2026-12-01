"""Isolated D3D12 validation of exact axial candidate on existing development renders."""
import argparse,hashlib,json,runpy,zipfile
from pathlib import Path
import numpy as np
HERE=Path(__file__).parent
T=runpy.run_path(str(HERE/'../teacher/train-presentation.py'))
C=runpy.run_path(str(HERE/'../teacher/context-presentation.py'))
def prepare(candidate,scenes,out):
    out.mkdir(exist_ok=True,parents=True)
    name='wide_axial_2028'
    with zipfile.ZipFile(candidate) as z:
      def unique(s):
        matches=[n for n in z.namelist() if n==s or n.endswith('/'+s)]
        assert len(matches)==1
        return matches[0]
      r=json.loads(z.read(unique('report.json')))
      assert r['selected_by_validation']==name and r['decisions'][name]['development_gate']
      m=json.loads(z.read(unique(name+'.json')))
    w=np.asarray(m['weights'],dtype='<f4')
    assert w.shape==(375,) and hashlib.sha256(w.tobytes()).hexdigest()==m['sha256']=='09e403fb1362bf742f32ce96c5d960626c03760789fd18a9afa54f40d2e3ef38'
    assert m['cap']==.08 and m['sample_offsets_yx']==[list(v) for v in C['OFFSETS']['wide_axial']]
    w.tofile(out/'candidate.bin')
    params=[w[:324].reshape(12,27).T,w[324:336],w[336:348],w[372]]
    np.testing.assert_array_equal(T['flatten'](params),w)
    load=runpy.run_path(str(HERE/'../teacher/mixed-appearance-study.py'))['load']
    with zipfile.ZipFile(scenes) as z:
      for i,seed in enumerate((1103,1229,1357,1481)):
        suffix=f'robust-holdout-{seed}/pair.npz'
        names=[n for n in z.namelist() if n==suffix or n.endswith('/'+suffix)]
        assert len(names)==1
        d=load(z,names[0].rsplit('/',1)[0],'material')
        assert d['meta']['source']['width']==256 and d['meta']['source']['height']==160
        # Exactly representable source texels isolate bypass correctness from
        # implementation-specific FP32 -> FP16 rounding in the WARP UAV.
        d={**d,'x':d['x'].astype('f2').astype('f4')}
        a=C['prepare'](d,'wide_axial')
        x=d['x'];ix=np.arange(len(x))
        y=np.concatenate([T['predict'](a,params,j,cap=.08) for j in np.array_split(ix,10)])
        alpha=(.2+.6*(ix%256)/255).astype('f2').astype('f4')[:,None]
        np.concatenate([x,alpha],1).astype('<f4').tofile(out/f'source-{i}.f32')
        np.concatenate([y,alpha],1).astype('<f2').tofile(out/f'expected-{i}.f16')
        (a['gate']==0).tofile(out/f'bypass-{i}.bool')
    print('candidate_sha256='+m['sha256'])
def verify(out):
    for i in range(4):
      src=np.fromfile(out/f'source-{i}.f32',dtype='<f4').reshape(-1,4).astype('f2')
      expected=np.fromfile(out/f'expected-{i}.f16',dtype='<f2').reshape(-1,4)
      actual=np.fromfile(out/f'actual-{i}.f16',dtype='<f2').reshape(-1,4)
      off=np.fromfile(out/f'off-{i}.f16',dtype='<f2').reshape(-1,4)
      bypass=np.fromfile(out/f'bypass-{i}.bool',dtype=bool)
      np.testing.assert_array_equal(src,off)
      np.testing.assert_array_equal(src[:,3],actual[:,3])
      np.testing.assert_array_equal(off[bypass],actual[bypass])
      np.testing.assert_allclose(actual,expected,rtol=0,atol=.0015)
      # Reject trivial all-bypass output and excessive per-channel gain.
      mask=src[:,:3].astype('f4')>.02
      ratio=actual[:,:3].astype('f4')[mask]/src[:,:3].astype('f4')[mask]
      assert np.max(np.abs(ratio-1))<=.0815
      assert np.any(actual[~bypass,:3]!=off[~bypass,:3])
      print('candidate_case='+str(i)+' max_error='+str(float(np.max(np.abs(actual.astype('f4')-expected.astype('f4')))))+' exact_off=1 exact_alpha=1 protected_pixels='+str(int(bypass.sum())))
    print('candidate_warp_reference_verified=4')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','verify']);p.add_argument('output',type=Path);p.add_argument('--candidate',type=Path);p.add_argument('--scenes',type=Path);a=p.parse_args()
    prepare(a.candidate,a.scenes,a.output) if a.mode=='prepare' else verify(a.output)
