"""Portable ONNX graph export, exact weight identity and actual ORT CPU parity.
No game adapter, GPU runtime authorization, or automatic release.
"""
import argparse,json,runpy
from pathlib import Path
import numpy as np
import torch
import onnx
import onnxruntime as ort
from sequence_dataset import sha,validate
F=runpy.run_path(str(Path(__file__).parent/'runway-factory.py'))
def export(dataset,frozen,out):
    torch.set_num_threads(2);out.mkdir(parents=True,exist_ok=False)
    m=validate(dataset);report=json.loads((frozen/'frozen.json').read_text())
    assert report['runtime_approved'] is False and report['dataset_sha256']==sha(dataset/'dataset.json')
    test=next(c for c in m['clips'] if c['split']=='test')
    with np.load(dataset/test['file'],allow_pickle=False) as z:
        ft,_=F['runtime_features'](z);rgb=z['input']
    result={'schema':1,'runtime_approved':False,'backend':'ONNX Runtime CPUExecutionProvider','models':{}}
    for n,r in report['models'].items():
        spec=tuple(r['spec']);ch,w,b,f=spec;weights=frozen/(n+'.npz');assert sha(weights)==r['sha256']
        model=F['restore'](weights,spec);path=out/(n+'.onnx')
        x=torch.from_numpy(ft[:1,...,:ch]).permute(0,3,1,2).contiguous()
        y=torch.from_numpy(rgb[:1]).permute(0,3,1,2).contiguous()
        torch.onnx.export(model,(x,y),str(path),input_names=['features','source_rgb'],output_names=['corrected_rgb'],opset_version=17,dynamic_axes={'features':{0:'batch',2:'height',3:'width'},'source_rgb':{0:'batch',2:'height',3:'width'},'corrected_rgb':{0:'batch',2:'height',3:'width'}},dynamo=False)
        graph=onnx.load(str(path));onnx.checker.check_model(graph)
        ops=sorted(set(n.op_type for n in graph.graph.node))
        assert not any(n.domain not in ('','ai.onnx') for n in graph.graph.node)
        opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
        sess=ort.InferenceSession(str(path),sess_options=opts,providers=['CPUExecutionProvider'])
        errors=[]
        # Real rendered input and dynamic 800p execution, plus odd extent.
        rng=np.random.default_rng(42)
        for aa,bb in [(ft[...,:ch],rgb),(rng.random((1,800,1280,ch),dtype=np.float32),rng.random((1,800,1280,3),dtype=np.float32)),(rng.random((1,65,101,ch),dtype=np.float32),rng.random((1,65,101,3),dtype=np.float32))]:
            a=np.ascontiguousarray(aa.transpose(0,3,1,2));b0=np.ascontiguousarray(bb.transpose(0,3,1,2))
            with torch.no_grad():ref=model(torch.from_numpy(a),torch.from_numpy(b0)).numpy()
            v=sess.run(['corrected_rgb'],{'features':a,'source_rgb':b0})[0]
            assert v.shape==ref.shape and np.isfinite(v).all() and np.all((v>=0)&(v<=1))
            err=float(np.max(np.abs(v-ref)));assert err<=2e-5,(n,err)
            errors.append({'shape':list(v.shape),'max_error':err})
        result['models'][n]={'model_sha256':r['sha256'],'onnx_sha256':sha(path),'bytes':path.stat().st_size,'operators':ops,'cases':errors,'input_channels':list(F['CHANNELS'][:ch]),'factor':f,'mac_800p':r['mac_800p']}
    (out/'export-report.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print('runway_export_json='+json.dumps(result,allow_nan=False),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('dataset',type=Path);a.add_argument('frozen',type=Path);a.add_argument('out',type=Path);x=a.parse_args();export(x.dataset,x.frozen,x.out)
