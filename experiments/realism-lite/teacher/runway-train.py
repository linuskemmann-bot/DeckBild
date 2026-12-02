"""Reusable PyTorch training entry point, CPU smoke or CUDA when available.
No arbitrary model pickle; freeze only finite array weights and hashed manifest.
Two model families share input/output; blind test never influences selection.
"""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from sequence_dataset import validate,warp_indices,CHANNELS,sha
class Block(nn.Module):
    def __init__(self,width):
        super().__init__();self.depth=nn.Conv2d(width,width,3,padding=1,groups=width);self.mix=nn.Conv2d(width,width,1)
    def forward(self,x):return x+self.mix(F.relu(self.depth(x)))
class Model(nn.Module):
    def __init__(self,channels,width,blocks):
        super().__init__();self.stem=nn.Conv2d(channels,width,3,padding=1);self.body=nn.Sequential(*(Block(width) for _ in range(blocks)));self.out=nn.Conv2d(width,3,1)
        nn.init.zeros_(self.out.weight);nn.init.zeros_(self.out.bias)
    def forward(self,x,rgb):
        low=F.avg_pool2d(x,2,2);r=self.out(self.body(F.relu(self.stem(low))))
        return (rgb+F.interpolate(.1*torch.tanh(r),size=rgb.shape[-2:],mode='bilinear',align_corners=False)).clamp(0,1)
def clip(root,c,device):
    with np.load(root/c['file'],allow_pickle=False) as z:
        def image(k):return torch.from_numpy(z[k].astype('f4')).permute(0,3,1,2).to(device)
        x,y,f=image('input'),image('target'),image('features')
        ids=[];masks=[]
        for i in range(1,len(x)):
            yy,xx,_=warp_indices(z['motion'][i]);ids.append(torch.from_numpy((yy*x.shape[-1]+xx).ravel()).long().to(device));masks.append(torch.from_numpy(z['history'][i].ravel()).to(device))
    return x,y,f,ids,masks
def losses(pred,x,y,ids,masks):
    spatial=(pred-y).abs().mean();res=pred-x;teacher=y-x;vals=[]
    for i,(idx,m) in enumerate(zip(ids,masks),1):
        if not m.any():continue
        # Compare temporal change of correction to teacher change, not naive
        # equality across lighting changes. No loss on invalid history.
        a=res[i].reshape(3,-1)-res[i-1].reshape(3,-1)[:,idx]
        b=teacher[i].reshape(3,-1)-teacher[i-1].reshape(3,-1)[:,idx]
        vals.append((a[:,m]-b[:,m]).abs().mean())
    temporal=torch.stack(vals).mean() if vals else spatial*0
    return spatial,temporal
def metric(model,d,ch):
    x,y,f,ids,m=d
    with torch.no_grad():
        p=model(f[:,:ch],x);a,b=losses(p,x,y,ids,m);ia,ib=losses(x,x,y,ids,m)
    return {'mae':float(a),'temporal_error':float(b),'identity_mae':float(ia),'identity_temporal_error':float(ib)}
def run(root,out,steps,device,seed):
    torch.manual_seed(seed);torch.set_num_threads(2)
    if device=='cuda' and not torch.cuda.is_available():raise RuntimeError('CUDA requested but unavailable')
    torch.use_deterministic_algorithms(True,warn_only=True)
    m=validate(root);out.mkdir(parents=True,exist_ok=False)
    train=[clip(root,c,device) for c in m['clips'] if c['split']=='train'];val=[clip(root,c,device) for c in m['clips'] if c['split']=='validation']
    report={'schema':1,'dataset_sha256':sha(root/'dataset.json'),'device':device,'steps':steps,'seed':seed,'runtime_approved':False,'models':{}}
    specs={'rgb_control':(3,24,2),'scene_small':(len(CHANNELS),24,2),'scene_wide':(len(CHANNELS),64,4)}
    for name,(ch,width,blocks) in specs.items():
        torch.manual_seed(seed)
        model=Model(ch,width,blocks).to(device);opt=torch.optim.AdamW(model.parameters(),lr=.001)
        for i in range(steps):
            x,y,f,ids,masks=train[i%len(train)];opt.zero_grad(set_to_none=True)
            a,b=losses(model(f[:,:ch],x),x,y,ids,masks);loss=a+.5*b
            if not torch.isfinite(loss):raise RuntimeError('nonfinite loss')
            loss.backward();nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step()
        rows=[metric(model,d,ch) for d in val]
        params={k:v.detach().cpu().numpy() for k,v in model.state_dict().items()};assert all(np.isfinite(v).all() for v in params.values())
        path=out/(name+'.npz');np.savez_compressed(path,**params)
        report['models'][name]={'channels':ch,'width':width,'blocks':blocks,'parameters':sum(v.size for v in params.values()),'sha256':sha(path),'validation':rows,'score':max(r['mae']+.5*r['temporal_error'] for r in rows)}
    report['preselected']=min(specs,key=lambda k:report['models'][k]['score'])
    (out/'frozen.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    # Only now open test data. Report all, never replace preselected candidate.
    tests=[clip(root,c,device) for c in m['clips'] if c['split']=='test']
    result={'preselected':report['preselected'],'runtime_approved':False,'models':{}}
    for name,(ch,width,blocks) in specs.items():
        path=out/(name+'.npz');assert sha(path)==report['models'][name]['sha256']
        model=Model(ch,width,blocks).to(device)
        with np.load(path,allow_pickle=False) as z:model.load_state_dict({k:torch.from_numpy(z[k]).to(device) for k in z.files},strict=True)
        result['models'][name]=[metric(model,d,ch) for d in tests]
    (out/'blind-report.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print('runway_training_json='+json.dumps({'frozen':report,'blind':result},allow_nan=False))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('dataset',type=Path);a.add_argument('out',type=Path);a.add_argument('--steps',type=int,default=40);a.add_argument('--device',choices=('cpu','cuda'),default='cpu');a.add_argument('--seed',type=int,default=18010);x=a.parse_args();assert 1<=x.steps<=1000000;run(x.dataset,x.out,x.steps,x.device,x.seed)
