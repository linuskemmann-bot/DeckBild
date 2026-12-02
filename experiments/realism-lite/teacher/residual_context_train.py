"""Direct bounded residual supervision and receptive-field ablation.
All candidates use the same 1107 coefficients and arithmetic MAC count.
No target-derived features at inference; no tuning on the new bridge tests.
"""
import argparse,json,runpy
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
from scipy.sparse.linalg import lsmr
from functools import lru_cache
from quality_ladder_train import P,FACT,SPEC,ladder,identity_copy,rows,gate,summary
from residual_diagnostic import interpolation
from sequence_dataset import sha
from reference_replay import dump
@lru_cache(maxsize=12)
def grid(h,w):return interpolation(h,w,2)
def target_coefficients(d):
    x,y,f,_,_=d;v=(y-x).permute(0,2,3,1).numpy();t,h,w,_=v.shape;A=grid(h,w)
    result=[]
    for a in v:
        if not a.any():result.append(np.zeros((h//2,w//2,3),'f4'));continue
        c=np.stack([np.clip(lsmr(A,a[...,i].ravel().astype('f8'),atol=1e-7,btol=1e-7,maxiter=100)[0],-.1,.1) for i in range(3)],-1)
        result.append(c.reshape(h//2,w//2,3).astype('f4'))
    return torch.from_numpy(np.stack(result)).permute(0,3,1,2).contiguous()
class Model(FACT['Model']):
    def __init__(self,dilations):
        super().__init__(*SPEC)
        self.dilations=tuple(dilations)
        for b,k in zip(self.body,self.dilations):b.depth.dilation=(k,k);b.depth.padding=(k,k)
    def residual(self,x):
        return .1*torch.tanh(self.out(self.body(F.relu(self.stem(F.avg_pool2d(x,2,2))))))
    def forward(self,x,rgb):
        return (rgb+F.interpolate(self.residual(x),size=rgb.shape[-2:],mode='bilinear',align_corners=False)).clamp(0,1)
def restore(path,dilations):
    m=Model(dilations)
    with np.load(path,allow_pickle=False) as z:m.load_state_dict({k:torch.from_numpy(z[k]) for k in z.files},strict=True)
    return m.eval()
def objective(model,d,ids,target,kind):
    x,y,f,idx,mask=d
    r=model.residual(f);p=(x+F.interpolate(r,size=x.shape[-2:],mode='bilinear',align_corners=False)).clamp(0,1)
    a,t=FACT['BASE']['losses'](p,x,y,idx,mask)
    if kind=='pixel':return a+.5*t
    # Supervise actual desired low-grid coefficients, including zeros. Charbonnier
    # and amplitude weighting reward real correction, not just a zero prediction.
    err=r-target
    coeff=(torch.sqrt(err.square()+1e-6)-.001)
    weight=1+3*(target.abs()/.05).clamp(0,1)
    pixel=(p-y).abs().mean(1)
    groups=[pixel[ids==k].mean() for k in torch.unique(ids) if (ids==k).sum()>=32]
    mat=torch.stack(groups).mean() if groups else a
    return .5*a+.25*mat+.5*t+(coeff*weight).mean()
def run(dataset,old,factory,prior,fresh,out,steps):
    torch.manual_seed(22190);torch.set_num_threads(2);torch.use_deterministic_algorithms(True,warn_only=True)
    out.mkdir(parents=True,exist_ok=False);cache=out/'cache';cache.mkdir()
    t,tf,tr=ladder(fresh/'residual-context-train','train')
    v,vf,vr=ladder(fresh/'residual-context-validation','validation')
    assert not tf&vf
    old_train=P['old_cases'](dataset,'train')+P['pairs'](old/'render-train','train',cache)
    old_val=P['old_cases'](dataset,'validation')+P['pairs'](old/'render-validation','validation',cache)
    pt,_,_=ladder(prior/'render-train','train')
    pv,_,_=ladder(prior/'render-validation','validation')
    # Preserve old validation and test boundaries. No historical test data in training.
    groups=[old_train,pt+t,[identity_copy(c) for c in old_train]]
    targets={c[0]:target_coefficients(c[1]) for g in groups for c in g}
    assert len(targets)==sum(map(len,groups))
    val=old_val+pv+v
    specs={'pixel_local':('pixel',(1,1)),'direct_local':('direct',(1,1)),'direct_context':('direct',(1,4)),'direct_wide_context':('direct',(2,8))}
    schedule=np.random.default_rng(22190).integers(0,2**31-1,size=steps)
    report={'runtime_approved':False,'steps':steps,'training_cases':[c[0] for g in groups for c in g],'fresh_train':tr,'fresh_validation':vr,'models':{}}
    original=factory/'frozen'/'scene_compact.npz';assert sha(original)==P['HASH']
    baseline=FACT['restore'](original,SPEC)
    report['baseline_validation']=rows(baseline,val)
    for n,(kind,dilations) in specs.items():
        torch.manual_seed(22190);model=Model(dilations);model.train();opt=torch.optim.AdamW(model.parameters(),lr=.0012)
        for i,k in enumerate(schedule):
            g=groups[i%3];name,d,ids=g[int(k)%len(g)]
            opt.zero_grad(set_to_none=True);l=objective(model,d,ids,targets[name],kind)
            if not torch.isfinite(l):raise ValueError('nonfinite loss')
            l.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step()
        model.eval();weights={k:v.detach().numpy() for k,v in model.state_dict().items()};assert sum(v.size for v in weights.values())==1107 and all(np.isfinite(v).all() for v in weights.values())
        p=out/(n+'.npz');np.savez_compressed(p,**weights)
        rr=rows(model,val);report['models'][n]={'sha256':sha(p),'parameters':1107,'dilations':dilations,'low_grid_receptive_field':1+2*sum(dilations),'mac_800p':FACT['cost'](*SPEC),'validation':rr,'gate':gate(rr)}
    eligible=[n for n in specs if report['models'][n]['gate']['passed']]
    report['selected']=min(eligible,key=lambda n:sum(r['mae']+.5*r['temporal'] for r in report['models'][n]['validation'])) if eligible else None
    dump(out/'frozen.json',report)
    b,bf,br=ladder(fresh/'residual-context-test','test');assert not bf&(tf|vf)
    pb,_,_=ladder(prior/'render-test','test')
    regression=P['old_cases'](dataset,'test')+P['pairs'](old/'render-test','test',cache)+P['pairs'](old/'render-head','test',cache)+pb
    result={'selected':report['selected'],'runtime_approved':False,'fresh_test':br,'models':{}}
    models={'identity':None,'baseline':baseline}
    for n,(_,dilations) in specs.items():
        p=out/(n+'.npz');assert sha(p)==report['models'][n]['sha256'];models[n]=restore(p,dilations)
    for n,m in models.items():
        rr=rows(m,b);result['models'][n]={'fresh':rr,'summary':summary(rr),'gate':gate(rr),'previous_regression':rows(m,regression)}
    result['independent_gate_pass']=bool(report['selected'] and result['models'][report['selected']]['gate']['passed'])
    dump(out/'blind.json',result)
    import shutil;shutil.rmtree(cache)
    print('residual_context_json='+json.dumps({'frozen':report,'blind':result},allow_nan=False),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('dataset','old','factory','prior','fresh','out'):a.add_argument(n,type=Path)
    a.add_argument('--steps',type=int,default=900);x=a.parse_args();assert 1<=x.steps<=10000;run(x.dataset,x.old,x.factory,x.prior,x.fresh,x.out,x.steps)
