"""Independent CPU reconstruction and stage checks for actual Vulkan output."""
import argparse,json,runpy
from pathlib import Path
import numpy as np
A=runpy.run_path(str(Path(__file__).parent/'../teacher/architecture-search.py'))
def main(frozen,build):
    h,w=160,256;yy,xx=np.indices((h,w));x=np.stack([32+(xx*7+yy*3)%192,32+(xx*3+yy*5)%192,32+(xx*5+yy*11)%192],-1).astype('f4')/256
    x[:h//8,:w//8]=[.25,.5,.75];d={'x':x.reshape(-1,3),'y':x.reshape(-1,3),'mask':np.ones(h*w,bool),'idx':np.ones(h*w,'i4'),'meta':{'source':{'height':h,'width':w}}}
    report={}
    for path in sorted(frozen.glob('*.json')):
        if path.name=='training-report.json':continue
        model=json.loads(path.read_text());p,spec=A['unpack'](model);f=spec[2];shape=(h//f,w//f,4);a=A['prepare'](d,f)
        raw=np.clip(A['infer'](a['f'],p)[0],-A['LIMIT'],A['LIMIT']).astype('f2').astype('f4').reshape(shape)
        expected=A['predict'](a,p).reshape(h,w,3)
        def read(suffix,shape):return np.fromfile(build/(path.stem+suffix+'.f16'),'<f2').astype('f4').reshape(shape)
        low=read('-on-low',shape);actual_raw=read('-on-raw',shape);out=read('-on-out',(h,w,4))
        assert np.isfinite(low).all() and np.isfinite(actual_raw).all() and np.isfinite(out).all()
        np.testing.assert_array_equal(low[:,:,3],1);np.testing.assert_array_equal(out[:,:,3],.75)
        e0=float(np.max(np.abs(low[:,:,:3]-a['low'])));e1=float(np.max(np.abs(actual_raw-raw)));e2=float(np.max(np.abs(out[:,:,:3]-expected)))
        assert e0<=.00049 and e1<=.001 and e2<=.0015,(path.stem,e0,e1,e2)
        np.testing.assert_array_equal(out.reshape(-1,4)[np.all(a['coef']==0,axis=1),:3],x.reshape(-1,3)[np.all(a['coef']==0,axis=1)])
        off=read('-off-out',(h,w,4));np.testing.assert_array_equal(off[:,:,:3],x);np.testing.assert_array_equal(off[:,:,3],.75)
        offraw=read('-off-raw',shape);np.testing.assert_array_equal(offraw[:,:,:3],0);np.testing.assert_array_equal(offraw[:,:,3],-2)
        report[path.stem]={'parameters':model['parameters'],'low_max_error':e0,'raw_max_error':e1,'output_max_error':e2,'bypass_exact':True,'alpha_exact':True}
    assert len(report)==5
    (build/'gpu-parity.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print('architecture_gpu_parity_json='+json.dumps(report,allow_nan=False))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('frozen',type=Path);a.add_argument('build',type=Path);v=a.parse_args();main(v.frozen,v.build)
