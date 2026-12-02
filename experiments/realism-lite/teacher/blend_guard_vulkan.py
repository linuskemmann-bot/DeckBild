"""Selected risk model with source-only guard: actual software Vulkan output
against PyTorch. Independent frozen weights, no quality re-selection."""
import argparse,json,subprocess
from pathlib import Path
import numpy as np
import torch
from residual_context_train import restore
from robust_temporal import Guard
from sequence_dataset import sha
HASH='02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e'
def run(weights,shader,exe,out):
    torch.set_num_threads(2);out.mkdir(parents=True,exist_ok=False)
    m=json.loads((weights/'frozen.json').read_text())
    assert m['selected']=='blend-0.125' and m['runtime_approved'] is False
    path=weights/'blend-0.125.npz';assert sha(path)==HASH==m['options']['blend-0.125']['sha256']
    names=['stem.weight','stem.bias']
    for i in range(2):names += [f'body.{i}.depth.weight',f'body.{i}.depth.bias',f'body.{i}.mix.weight',f'body.{i}.mix.bias']
    names+=['out.weight','out.bias']
    with np.load(path,allow_pickle=False) as z:k=np.concatenate([z[n].ravel() for n in names]).astype('<f4')
    assert k.size==1107
    wf=out/'weights.f32';k.tofile(wf);model=Guard(restore(path,(1,4)),.1,False);results=[]
    for h,w in ((24,32),(65,101),(160,256)):
        rng=np.random.default_rng(42);x=rng.uniform(.03,.85,(h,w,3)).astype('f4');f=rng.random((h,w,11),dtype=np.float32)
        x[0]=1;x[1]=0;f[...,10]=1;f[:,0,10]=0;f[...,:3]=x
        name=f'guard-{h}x{w}';inp=out/(name+'-input.f32');prefix=out/name
        np.concatenate([f.ravel(),x.ravel()]).astype('<f4').tofile(inp)
        with torch.no_grad():ref=model(torch.from_numpy(f.transpose(2,0,1)[None].copy()),torch.from_numpy(x.transpose(2,0,1)[None].copy())).numpy()[0].transpose(1,2,0)
        subprocess.run([str(exe.resolve()),str(shader.resolve()),str(inp),str(wf),str(prefix),str(w),str(h),'11','16','2','2','1','4','1'],check=True,timeout=60)
        on=np.fromfile(str(prefix)+'-on.f32','<f4').reshape(h,w,3);off=np.fromfile(str(prefix)+'-off.f32','<f4').reshape(h,w,3)
        protected=(f[...,10]==0)|(x.max(-1)>=.98)|(x.max(-1)<=.005)
        error=float(np.max(np.abs(on-ref)))
        assert error<=2e-5 and np.array_equal(off,x) and np.array_equal(on[protected],x[protected])
        assert np.any(on[~protected]!=x[~protected])
        results.append({'shape':[h,w],'max_error':error,'off_exact':True,'protected_exact':True,'protected_pixels':int(protected.sum())})
    report={'software_vulkan_only':True,'runtime_approved':False,'candidate':m['selected'],'model_sha256':HASH,'full_feature_buffer_only':True,'cases':results}
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print('blend_guard_vulkan_json='+json.dumps(report))
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('weights','shader','exe','out'):a.add_argument(n,type=Path)
    x=a.parse_args();run(x.weights,x.shader,x.exe,x.out)
