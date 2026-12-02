"""Export fixed weight ABI and compare real Vulkan dispatch with PyTorch.
Use only portable reference inference; no GPU timing claim."""
import argparse,json,runpy,subprocess
from pathlib import Path
import numpy as np
import torch
from sequence_dataset import sha,validate
F=runpy.run_path(str(Path(__file__).parent/'runway-factory.py'))
def run(dataset,frozen,shader,exe,out):
    torch.set_num_threads(2);out.mkdir(parents=True,exist_ok=False)
    m=validate(dataset);report=json.loads((frozen/'frozen.json').read_text())
    assert report['dataset_sha256']==sha(dataset/'dataset.json') and report['runtime_approved'] is False
    test=next(c for c in m['clips'] if c['split']=='test')
    with np.load(dataset/test['file'],allow_pickle=False) as z:
        ft,_=F['runtime_features'](z);rgb=z['input']
    result={}
    for n,r in report['models'].items():
        if n=='scene_teacher':continue
        spec=tuple(r['spec']);ch,w,b,f=spec;path=frozen/(n+'.npz');assert sha(path)==r['sha256']
        model=F['restore'](path,spec)
        names=['stem.weight','stem.bias']
        for j in range(b):names += [f'body.{j}.depth.weight',f'body.{j}.depth.bias',f'body.{j}.mix.weight',f'body.{j}.mix.bias']
        names+=['out.weight','out.bias']
        state=model.state_dict();assert set(names)==set(state)
        flat=np.concatenate([state[k].numpy().ravel() for k in names]).astype('<f4');assert flat.size==r['parameters']
        weights=out/(n+'.f32');flat.tofile(weights)
        cases=[]
        for i,(a,x) in enumerate([(ft[1,...,:ch],rgb[1]),(ft[2,:65,:101,:ch],rgb[2,:65,:101])]):
            h,W,_=a.shape;prefix=out/(n+'-'+str(i))
            inp=Path(str(prefix)+'-input.f32');np.concatenate([a.ravel(),x.ravel()]).astype('<f4').tofile(inp)
            with torch.no_grad():ref=model(torch.from_numpy(np.ascontiguousarray(a.transpose(2,0,1)[None])),torch.from_numpy(np.ascontiguousarray(x.transpose(2,0,1)[None]))).numpy()[0].transpose(1,2,0)
            subprocess.run([str(exe.resolve()),str(shader.resolve()),str(inp),str(weights),str(prefix),str(W),str(h),str(ch),str(w),str(b),str(f)],check=True,timeout=90)
            actual=np.fromfile(str(prefix)+'-on.f32','<f4').reshape(h,W,3);off=np.fromfile(str(prefix)+'-off.f32','<f4').reshape(h,W,3)
            assert np.isfinite(actual).all() and np.array_equal(off,x)
            err=float(np.max(np.abs(actual-ref)));assert err<=2e-5,(n,err)
            cases.append({'shape':[h,W,3],'max_error':err,'off_exact':True})
        result[n]={'model_sha256':r['sha256'],'flat_weights_sha256':sha(weights),'cases':cases}
    evidence={'runtime_approved':False,'software_vulkan_only':True,'models':result}
    (out/'vulkan-report.json').write_text(json.dumps(evidence,indent=2,allow_nan=False)+'\n')
    print('runway_vulkan_json='+json.dumps(evidence,allow_nan=False),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('dataset','frozen','shader','exe','out'):a.add_argument(n,type=Path)
    x=a.parse_args();run(x.dataset,x.frozen,x.shader,x.exe,x.out)
