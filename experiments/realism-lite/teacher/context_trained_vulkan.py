"""Actual Vulkan readback for the common dilated CNN ABI. Frozen prior
weights establish execution parity, not quality of the new architecture."""
import argparse,json,subprocess
from pathlib import Path
import numpy as np
import torch
from residual_context_train import restore
from sequence_dataset import sha
def run(weights,shader,exe,out):
    torch.set_num_threads(2);out.mkdir(parents=True,exist_ok=False)
    report=json.loads((weights/'frozen.json').read_text());assert report['runtime_approved'] is False
    names=['stem.weight','stem.bias']
    for i in range(2):names += [f'body.{i}.depth.weight',f'body.{i}.depth.bias',f'body.{i}.mix.weight',f'body.{i}.mix.bias']
    names+=['out.weight','out.bias']
    results=[]
    for name in ('pixel_local','direct_local','direct_context','direct_wide_context'):
        info=report['models'][name];d=tuple(info['dilations']);path=weights/(name+'.npz');assert sha(path)==info['sha256']
        with np.load(path,allow_pickle=False) as z:
            assert set(z.files)==set(names);k=np.concatenate([z[n].ravel() for n in names]).astype('<f4')
        assert k.size==1107
        wf=out/(name+'-weights.f32');k.tofile(wf)
        model=restore(path,d)
        for h,w in ((24,32),(65,101)):
            rng=np.random.default_rng(42);x=rng.random((h,w,3),dtype=np.float32);f=rng.random((h,w,11),dtype=np.float32);f[...,:3]=x
            case=f'{name}-d{d[0]}-{d[1]}-{h}x{w}';inp=out/(case+'-input.f32');prefix=out/case
            np.concatenate([f.ravel(),x.ravel()]).astype('<f4').tofile(inp)
            with torch.no_grad():ref=model(torch.from_numpy(f.transpose(2,0,1)[None].copy()),torch.from_numpy(x.transpose(2,0,1)[None].copy())).numpy()[0].transpose(1,2,0)
            subprocess.run([str(exe.resolve()),str(shader.resolve()),str(inp),str(wf),str(prefix),str(w),str(h),'11','16','2','2',str(d[0]),str(d[1])],check=True,timeout=60)
            on=np.fromfile(str(prefix)+'-on.f32','<f4').reshape(h,w,3);off=np.fromfile(str(prefix)+'-off.f32','<f4').reshape(h,w,3)
            error=float(np.max(np.abs(on-ref)));assert error<=2e-5 and np.array_equal(off,x)
            results.append({'model':name,'sha256':info['sha256'],'dilation':d,'shape':[h,w],'max_error':error,'off_exact':True})
    r={'software_vulkan_only':True,'runtime_approved':False,'frozen_manifest_sha256':sha(weights/'frozen.json'),'cases':results}
    (out/'report.json').write_text(json.dumps(r,indent=2)+'\n');print('context_trained_vulkan_json='+json.dumps(r))
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('weights','shader','exe','out'):a.add_argument(n,type=Path)
    x=a.parse_args();run(x.weights,x.shader,x.exe,x.out)
