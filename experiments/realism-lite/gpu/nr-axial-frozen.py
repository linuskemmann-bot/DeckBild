"""Frozen-model GPU parity on both independent holdout scenes, with and without
synthetic overlays. Measure, never alter, quality status from CPU holdout."""
import argparse,runpy,zipfile,json,subprocess
from pathlib import Path
import numpy as np
HERE=Path(__file__).parent
T=runpy.run_path(str(HERE.parent/'teacher/nr-axial-student.py'));P,V,O=T['P'],T['V'],T['O']
def read(z,name):
    hits=[k for k in z.namelist() if k==name or k.endswith('/'+name)]
    assert len(hits)==1,(name,hits)
    return z.read(hits[0])
def main(base,frozen,holdout,build,out):
    out.mkdir(parents=True,exist_ok=False)
    p0=P['baseline'](base)
    np.concatenate([v.ravel() for v in p0]).astype('<f4').tofile(build/'base.f32')
    with zipfile.ZipFile(frozen) as z:
        training=json.loads(read(z,'training-report.json'))
        models={n:json.loads(read(z,n+'.json')) for n in ('axial6','axial8','axial12')}
        assert all(m['sha256']==training['models'][n]['sha256'] for n,m in models.items())
    with zipfile.ZipFile(holdout) as z:
        report=json.loads(read(z,'report.json'))
        root=out/'fixtures';root.mkdir()
        for name in ('alley-10701','shrine-10702'):
            d=root/name;d.mkdir();(d/'pair.npz').write_bytes(read(z,name+'/pair.npz'))
    ds=P['new_scenes'](root,'test');results={}
    for n,m in models.items():
        p=T['unpack'](m);w=m['width'];flat=np.asarray(m['weights'],'<f4');flat.tofile(build/(n+'.f32'))
        for index,d in enumerate(ds):
            for suffix,data in (('clean',d),('overlay',O['overlay'](d,10600+index))):
                data={**data,'x':data['x'].astype('f2').astype('f4')}
                h,ww=V['shape'](data);folder=root/'dispatch';folder.mkdir(exist_ok=True)
                src=np.concatenate([data['x'],np.full((h*ww,1),.75,'f4')],1).astype('<f4');src.tofile(folder/'full.f32')
                flat.tofile(folder/'weights.f32')
                subprocess.run([str((build/'nr-axial-fixture').resolve()),str(build.resolve()),str(folder.resolve()),str(ww),str(h),str(w),'0'],check=True)
                result=np.fromfile(folder/'out-0.f16',dtype='<f2').astype('f4').reshape(h*ww,4)
                assert np.isfinite(result).all() and (result[:,3]==.75).all()
                a=T['prepare'](data);expected=T['predict'](a,p);err=float(np.max(np.abs(expected-result[:,:3])))
                assert err<=.001
                flatmask=(a['tone']==0)&(a['structure']==0);np.testing.assert_array_equal(result[flatmask],src[flatmask])
                results[n+'/'+d['name']+'-'+suffix]={'max_gpu_cpu_error':err,'flat_exact':True,'cpu_quality_gate':report['gates'][n]}
    import shutil;shutil.rmtree(root)
    (out/'frozen-parity.json').write_text(json.dumps({'models':results,'runtime_approved':False},indent=2))
    print('nr_axial_frozen_gpu_json='+json.dumps(results))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('base','frozen','holdout','build','out'):p.add_argument(n,type=Path)
    a=p.parse_args();main(a.base,a.frozen,a.holdout,a.build,a.out)
