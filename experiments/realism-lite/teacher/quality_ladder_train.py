"""Controlled fixed-cost training with genuinely rendered low/medium/target
inputs and exact identity anchors. Same 1107 weights ABI, no new runtime
operator. Teacher pixels and object IDs never enter inference features.
"""
import argparse,json,runpy
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
from sequence_dataset import sha
from prepare_tensors import read_exr,prepare
from reference_replay import dump
P=runpy.run_path(str(Path(__file__).parent/'perspective_train.py'))
FACT=P['FACT'];SPEC=P['SPEC'];HASH=P['HASH']
BALANCED_HASH='fc5c8a3592ab78b76500d4ab3feaf1b5c572cc0b45379a3a45c48b476c1e99ee'
def image(a):return torch.from_numpy(np.ascontiguousarray(a,dtype='f4')).permute(0,3,1,2)
def ladder(root,split):
    result=[];families=set();receipts=[]
    for p in sorted(root.glob('**/manifest.json')):
        m=json.loads(p.read_text());assert m['schema']==2 and m['split']==split and m['license']=='CC0-1.0' and m['quality_ladder']==['low','medium','target']
        h,w=m['height'],m['width'];assert (h,w)==(160,256)
        raw={}
        for n in ('low','medium','target'):
            r=m['files'][n];q=p.parent/(n+'.exr')
            assert r['file']==q.name and q.stat().st_size==r['bytes'] and sha(q)==r['sha256']
            raw[n]=read_exr(q,'ViewLayer')
        families.add(m['asset_id'].rsplit('-',1)[0])
        receipts.append({'scene':m['asset_id'],'manifest_sha256':sha(p),'source_hashes':{n:m['files'][n]['sha256'] for n in raw}})
        for level in ('low','medium','identity'):
            v=prepare(raw['low' if level=='identity' else level],raw['target'],(h,w))
            x=v['target'] if level=='identity' else v['input'];y=v['target']
            f=np.zeros((1,h,w,11),'f4');f[0,...,:3]=x;f[0,...,3]=np.log1p(v['depth'])/4;f[0,...,10]=v['valid']
            d=(image(x[None]),image(y[None]),image(f),[],[])
            result.append((m['asset_id']+'-'+level,d,torch.from_numpy(v['object_index'][None].copy())))
    assert result and len({c[0] for c in result})==len(result)
    return result,families,receipts
def identity_copy(c):
    name,d,ids=c;x,y,f,_,_=d
    # Use one target still; do not retain incompatible history or motion.
    z=f[:1].clone();z[:,:3]=y[:1];z[:,4:10]=0
    return (name+'-identity',(y[:1],y[:1],z,[],[]),ids[:1])
def adaptive_loss(pred,d,ids,kind):
    x,y,f,idx,mask=d
    a,t=FACT['BASE']['losses'](pred,x,y,idx,mask)
    if kind=='uniform':return a+.5*t
    r=pred-x;truth=y-x
    err=(pred-y).abs().mean(1)
    groups=[err[ids==k].mean() for k in torch.unique(ids) if (ids==k).sum()>=32]
    balanced=torch.stack(groups).mean() if groups else a
    # Directly supervise unnecessary change and excess correction. Both
    # target-dependent terms are training only, not a runtime confidence oracle.
    quiet=truth.abs().mean(1)<.01
    protect=r.abs().mean(1)[quiet].mean() if quiet.any() else a*0
    excess=F.relu(r.abs()-truth.abs()-.002).mean()
    return .65*a+.35*balanced+1.25*t+.65*protect+.45*excess
def rows(model,cases):
    out=[]
    for c in cases:
        r=P['metrics'](model,c);_,d,_=c;x,y,f,_,_=d
        with torch.no_grad():
            pred=x if model is None else model(f,x)
            quiet=(y-x).abs().mean(1)<.01
            delta=(pred-x).abs().mean(1)
            r['quiet_change']=float(delta[quiet].mean()) if quiet.any() else 0.
            r['correction_mean']=float(delta.mean())
        out.append(r)
    return out
def gate(r):
    # Identity anchors must remain almost unchanged, and useful corrections
    # must improve aggregate low/medium error rather than win by doing nothing.
    correction=[v for v in r if v['identity']>1e-6]
    identity=[v for v in r if v['identity']<=1e-6]
    checks={'all_case_nonregression':all(v['mae']<=v['identity']+.001 for v in correction),
        'protected_materials':all(m['mae']<=m['identity']+.003 for v in correction for m in v['materials'].values()),
        'temporal':all(v['temporal']<=v['identity_temporal']+.0005 for v in correction),
        'identity_anchors':bool(identity) and all(v['mae']<=.002 for v in identity),
        'aggregate_gain':bool(correction) and sum(v['mae'] for v in correction)<=.98*sum(v['identity'] for v in correction)}
    return {'checks':checks,'passed':all(checks.values())}
class Scale:
    def __init__(self,model,alpha):self.model=model;self.alpha=alpha
    def __call__(self,f,x):return x+self.alpha*(self.model(f,x)-x)
def summary(r):
    return {level:{'n':len(v),'mae':sum(x['mae'] for x in v)/len(v),'identity':sum(x['identity'] for x in v)/len(v)} for level in ('low','medium','identity','other') if (v:=[x for x in r if (x['case'].rsplit('-',1)[-1] if x['case'].rsplit('-',1)[-1] in ('low','medium','identity') else 'other')==level])}
def train(dataset,old,factory,previous,fresh,out,steps):
    torch.manual_seed(21190);torch.set_num_threads(2);torch.use_deterministic_algorithms(True,warn_only=True)
    out.mkdir(parents=True,exist_ok=False);cache=out/'cache';cache.mkdir()
    original=factory/'frozen'/'scene_compact.npz';assert sha(original)==HASH
    prior=previous/'balanced.npz';assert sha(prior)==BALANCED_HASH
    base=FACT['restore'](original,SPEC);balanced=FACT['restore'](prior,SPEC)
    t,tf,tr=ladder(fresh/'quality-ladder-train','train')
    v,vf,vr=ladder(fresh/'quality-ladder-validation','validation');assert not tf&vf
    train_old=P['old_cases'](dataset,'train')+P['pairs'](old/'render-train','train',cache)
    val=P['old_cases'](dataset,'validation')+P['pairs'](old/'render-validation','validation',cache)+v
    # Identical samples and fixed schedule for challengers. Include exact
    # identity anchors from previously rendered train scenes, never test.
    groups=[train_old,t,[identity_copy(c) for c in train_old]]
    schedule=np.random.default_rng(21190).integers(0,2**31-1,size=steps)
    report={'runtime_approved':False,'steps':steps,'parameters':1107,'starting_sha256':HASH,'prior_balanced_sha256':BALANCED_HASH,'fresh_train':tr,'fresh_validation':vr,'train_families':sorted(tf),'validation_families':sorted(vf),'models':{}}
    # A cheap global correction-strength control. Frozen before new test.
    controls={}
    for alpha in (0.,.125,.25,.5,.75,1.):
        rr=rows(Scale(balanced,alpha),val);controls[str(alpha)]={'validation':rr,'gate':gate(rr)}
    a0=min(controls,key=lambda k:sum(r['mae']+.5*r['temporal'] for r in controls[k]['validation']))
    report['scale_control']={'selected_alpha':float(a0),'options':controls}
    report['models']['baseline']={'validation':rows(base,val)}
    report['models']['prior_balanced']={'validation':rows(balanced,val)}
    for kind in ('uniform','adaptive','adaptive_zero'):
        torch.manual_seed(21190);model=FACT['Model'](*SPEC) if kind=='adaptive_zero' else FACT['restore'](original,SPEC)
        model.train();opt=torch.optim.AdamW(model.parameters(),lr=.0008)
        for i,k in enumerate(schedule):
            g=groups[i%3];_,d,ids=g[int(k)%len(g)];x,y,f,_,_=d
            opt.zero_grad(set_to_none=True);l=adaptive_loss(model(f,x),d,ids,'uniform' if kind=='uniform' else 'adaptive')
            if not torch.isfinite(l):raise ValueError('nonfinite loss')
            l.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step()
        model.eval();weights={k:v.detach().numpy() for k,v in model.state_dict().items()};assert sum(v.size for v in weights.values())==1107 and all(np.isfinite(v).all() for v in weights.values())
        p=out/(kind+'.npz');np.savez_compressed(p,**weights)
        rr=rows(model,val);report['models'][kind]={'sha256':sha(p),'validation':rr,'gate':gate(rr)}
    eligible=[n for n in ('uniform','adaptive','adaptive_zero') if report['models'][n]['gate']['passed']]
    # No selection by test outcome. Scale-only baseline remains a control.
    report['selected']=min(eligible,key=lambda n:sum(r['mae']+.5*r['temporal'] for r in report['models'][n]['validation'])) if eligible else None
    dump(out/'frozen.json',report)
    b,bf,br=ladder(fresh/'quality-ladder-test','test');assert not bf&(tf|vf)
    regression=P['old_cases'](dataset,'test')+P['pairs'](old/'render-test','test',cache)+P['pairs'](old/'render-head','test',cache)
    result={'selected':report['selected'],'runtime_approved':False,'fresh_test':br,'test_families':sorted(bf),'models':{}}
    models={'identity':None,'baseline':base,'prior_balanced':balanced,'scale_control':Scale(balanced,float(a0))}
    for n in ('uniform','adaptive','adaptive_zero'):
        p=out/(n+'.npz');assert sha(p)==report['models'][n]['sha256'];models[n]=FACT['restore'](p,SPEC)
    for n,model in models.items():
        rr=rows(model,b);result['models'][n]={'fresh':rr,'summary':summary(rr),'gate':gate(rr),'previous_regression':rows(model,regression)}
    result['independent_gate_pass']=bool(report['selected'] and result['models'][report['selected']]['gate']['passed'])
    dump(out/'blind.json',result)
    import shutil;shutil.rmtree(cache)
    print('quality_ladder_json='+json.dumps({'frozen':report,'blind':result},allow_nan=False),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('dataset','old','factory','previous','fresh','out'):a.add_argument(n,type=Path)
    a.add_argument('--steps',type=int,default=540);x=a.parse_args();assert 1<=x.steps<=10000;train(x.dataset,x.old,x.factory,x.previous,x.fresh,x.out,x.steps)
