"""Reusable scene-model factory. Train from verified corpus, no renderer dependency.
FFX-compatible logical feature subset: RGB, linearized depth, backward motion,
reprojected previous input and confidence. No normal or object-ID input.
Depth confidence is synthetic orthographic only; game decoding is not approved.
"""
import argparse,json,runpy
from pathlib import Path
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from sequence_dataset import validate,warp_indices,sha
BASE=runpy.run_path(str(Path(__file__).parent/'runway-train.py'))
Block=BASE['Block']
CHANNELS=('rgb.r','rgb.g','rgb.b','depth.log','motion.x','motion.y','previous.r','previous.g','previous.b','history.valid','geometry.valid')
SPECS={'rgb_control':(3,16,2,2),'scene_compact':(11,16,2,2),'scene_context':(11,32,3,4),'scene_teacher':(11,64,6,2)}
class Model(nn.Module):
    def __init__(self,ch,width,blocks,factor):
        super().__init__();self.factor=factor
        self.stem=nn.Conv2d(ch,width,1);self.body=nn.Sequential(*(Block(width) for _ in range(blocks)));self.out=nn.Conv2d(width,3,1)
        nn.init.zeros_(self.out.weight);nn.init.zeros_(self.out.bias)
    def forward(self,x,rgb):
        low=F.avg_pool2d(x,self.factor,self.factor);r=self.out(self.body(F.relu(self.stem(low))))
        return (rgb+F.interpolate(.1*torch.tanh(r),size=rgb.shape[-2:],mode='bilinear',align_corners=False)).clamp(0,1)
def runtime_features(z):
    x=z['input'];dep=z['depth'];valid=z['geometry'];motion=z['motion'];t,h,w,_=x.shape
    f=np.zeros((t,h,w,11),'f4');f[...,:3]=x;f[...,3]=np.log1p(np.where(valid,dep,0))/4;f[...,4:6]=motion/np.array([w,h],'f4');f[...,10]=valid
    masks=[]
    for i in range(1,t):
        yy,xx,inside=warp_indices(motion[i])
        mask=inside&valid[i]&valid[i-1,yy,xx]&np.isclose(dep[i],dep[i-1,yy,xx],rtol=1e-4,atol=2e-3)
        f[i,...,6:9]=np.where(mask[...,None],x[i-1,yy,xx],0);f[i,...,9]=mask;masks.append(mask)
    assert np.isfinite(f).all() and not f[0,...,4:10].any()
    return f,np.stack(masks)
def clip(root,c,device):
    with np.load(root/c['file'],allow_pickle=False) as z:
        f,masks=runtime_features(z)
        # Ground truth IDs used exclusively to assess visibility, not model input.
        oracle=z['history'][1:];fp=int((masks&~oracle).sum());fn=int((~masks&oracle).sum())
        def image(a):return torch.from_numpy(a.astype('f4')).permute(0,3,1,2).to(device)
        x,y,feat=image(z['input']),image(z['target']),image(f)
        ids=[];m=[]
        for i in range(1,len(x)):
            yy,xx,_=warp_indices(z['motion'][i]);ids.append(torch.from_numpy((yy*x.shape[-1]+xx).ravel()).long().to(device));m.append(torch.from_numpy(z['history'][i].ravel()).to(device))
        return (x,y,feat,ids,m),{'false_accept':fp,'false_reject':fn,'oracle_valid':int(oracle.sum()),'pixels':int(oracle.size)}
def evaluate(model,d,ch):
    return BASE['metric'](model,d,ch)
def cost(ch,w,b,f):
    return (ch*w+b*(9*w+w*w)+w*3)*(1280//f)*(800//f)
def restore(path,spec,device='cpu'):
    model=Model(*spec).to(device)
    with np.load(path,allow_pickle=False) as z:model.load_state_dict({k:torch.from_numpy(z[k]).to(device) for k in z.files},strict=True)
    return model.eval()
def train(root,out,steps,device,seed):
    torch.manual_seed(seed);torch.set_num_threads(2)
    if device=='cuda' and not torch.cuda.is_available():raise RuntimeError('CUDA requested but unavailable')
    torch.use_deterministic_algorithms(True,warn_only=True)
    m=validate(root);out.mkdir(parents=True,exist_ok=False)
    train=[clip(root,c,device)[0] for c in m['clips'] if c['split']=='train']
    validation=[clip(root,c,device)[0] for c in m['clips'] if c['split']=='validation']
    report={'schema':2,'dataset_sha256':sha(root/'dataset.json'),'device':device,'steps':steps,'seed':seed,'runtime_approved':False,'channels':CHANNELS,'models':{}}
    for name,spec in SPECS.items():
        ch,w,b,f=spec;torch.manual_seed(seed);model=Model(*spec).to(device);opt=torch.optim.AdamW(model.parameters(),lr=.001)
        for i in range(steps):
            x,y,feat,ids,masks=train[i%len(train)];opt.zero_grad(set_to_none=True)
            a,t=BASE['losses'](model(feat[:,:ch],x),x,y,ids,masks);loss=a+.5*t
            if not torch.isfinite(loss):raise RuntimeError('nonfinite loss')
            loss.backward();nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step()
        params={k:v.detach().cpu().numpy() for k,v in model.state_dict().items()};assert all(np.isfinite(v).all() for v in params.values())
        p=out/(name+'.npz');np.savez_compressed(p,**params)
        rows=[evaluate(model,d,ch) for d in validation]
        # The wide teacher is research-only. Selection uses only validation,
        # no guessed GPU throughput from MACs.
        report['models'][name]={'spec':spec,'parameters':sum(v.size for v in params.values()),'mac_800p':cost(*spec),'sha256':sha(p),'validation':rows,'score':max(r['mae']+.5*r['temporal_error'] for r in rows)}
    candidates=[n for n in SPECS if n!='scene_teacher']
    report['pareto']=[n for n in candidates if not any(report['models'][k]['score']<=report['models'][n]['score'] and report['models'][k]['mac_800p']<=report['models'][n]['mac_800p'] and (report['models'][k]['score']<report['models'][n]['score'] or report['models'][k]['mac_800p']<report['models'][n]['mac_800p']) for k in candidates if k!=n)]
    report['preselected']=min(report['pareto'],key=lambda n:report['models'][n]['score'])
    (out/'frozen.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    test=[clip(root,c,device) for c in m['clips'] if c['split']=='test']
    result={'preselected':report['preselected'],'runtime_approved':False,'visibility': [v for _,v in test],'models':{}}
    for name,spec in SPECS.items():
        p=out/(name+'.npz');assert sha(p)==report['models'][name]['sha256']
        model=restore(p,spec,device);result['models'][name]=[evaluate(model,d,spec[0]) for d,_ in test]
    (out/'blind-report.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print('runway_factory_json='+json.dumps({'frozen':report,'blind':result},allow_nan=False),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('dataset',type=Path);a.add_argument('out',type=Path);a.add_argument('--steps',type=int,default=80);a.add_argument('--device',choices=('cpu','cuda'),default='cpu');a.add_argument('--seed',type=int,default=19110);x=a.parse_args();assert 1<=x.steps<=1000000;train(x.dataset,x.out,x.steps,x.device,x.seed)
