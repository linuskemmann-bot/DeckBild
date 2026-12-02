"""Material-balanced fine-tuning on old training clips + fresh perspective pairs.
Same 1107-parameter network and identical starting weights for both challengers.
No teacher or object label in network inputs. No automatic release.
"""
import argparse,json,runpy
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
from sequence_dataset import validate,sha
from prepare_tensors import convert
from reference_replay import dump
FACT=runpy.run_path(str(Path(__file__).parent/'runway-factory.py'))
SPEC=(11,16,2,2)
HASH='3399d4ee021b5b92f944be1c53bfca0ec3bf06de57748cd5f8e74a3573250369'
def timage(x):return torch.from_numpy(np.ascontiguousarray(x,dtype='f4')).permute(0,3,1,2)
def old_cases(root,split):
    result=[]
    for c in validate(root)['clips']:
        if c['split']!=split:continue
        d,_=FACT['clip'](root,c,'cpu')
        with np.load(root/c['file'],allow_pickle=False) as z:ids=torch.from_numpy(z['object_index'].copy())
        result.append((c['clip_id'],d,ids))
    return result
def pairs(root,split,cache):
    result=[]
    for i,p in enumerate(sorted(root.glob('**/manifest.json'))):
        m=json.loads(p.read_text());assert m['split']==split
        name=p.parent.name+'-'+m['asset_id'];out=cache/(root.name+'-'+split+'-'+str(i)+'.npz')
        convert(p,out)
        with np.load(out,allow_pickle=False) as z:
            x=z['input'][None];y=z['target'][None];g=z['valid'];depth=z['depth']
            f=np.zeros((*x.shape[:3],11),'f4');f[...,:3]=x;f[...,3]=np.log1p(np.where(g,depth,0))/4;f[...,10]=g
            d=timage(x),timage(y),timage(f),[],[];ids=torch.from_numpy(z['object_index'][None].copy())
        result.append((name,d,ids))
    assert result,root
    return result
def loss(p,d,ids,kind):
    x,y,f,idx,mask=d
    a,t=FACT['BASE']['losses'](p,x,y,idx,mask)
    if kind=='uniform':return a+.5*t
    err=(p-y).abs().mean(1)
    groups=[err[ids==k].mean() for k in torch.unique(ids) if (ids==k).sum()>=32]
    balanced=torch.stack(groups).mean() if groups else a
    # Don't invent a correction in areas that the teacher leaves nearly alone.
    quiet=((y-x).abs().mean(1)<.01)
    preserve=(p-x).abs().mean(1)[quiet].mean() if quiet.any() else a*0
    # Penalize gradients of correction differing from the teacher, not sharpen
    # every edge indiscriminately.
    r=p-y
    edge=(r[:,:,:,1:]-r[:,:,:,:-1]).abs().mean()+(r[:,:,1:,:]-r[:,:,:-1,:]).abs().mean()
    return .5*a+.5*balanced+1.5*t+.20*preserve+.15*edge
def metrics(model,c):
    name,d,ids=c;x,y,f,idx,mask=d
    with torch.no_grad():
        p=x if model is None else model(f,x)
        a,t=FACT['BASE']['losses'](p,x,y,idx,mask);ia,it=FACT['BASE']['losses'](x,x,y,idx,mask)
        err=(p-y).abs().mean(1);orig=(x-y).abs().mean(1)
        materials={str(int(k)):{'mae':float(err[ids==k].mean()),'identity':float(orig[ids==k].mean())} for k in torch.unique(ids) if (ids==k).sum()>=32}
    return {'case':name,'mae':float(a),'identity':float(ia),'temporal':float(t),'identity_temporal':float(it),'materials':materials}
def eligible(rows,baseline):
    # Predeclared: no scene worse than identity by >.001, no material >.003,
    # no temporal regression above .0005 vs identity, and average spatial gain
    # vs frozen baseline. Selection never uses blind scenes.
    return all(r['mae']<=r['identity']+.001 and r['temporal']<=r['identity_temporal']+.0005 and all(v['mae']<=v['identity']+.003 for v in r['materials'].values()) for r in rows) and sum(r['mae'] for r in rows)<sum(r['mae'] for r in baseline)
def run(dataset,shards,factory,out,steps):
    torch.manual_seed(20112);torch.set_num_threads(2);torch.use_deterministic_algorithms(True,warn_only=True)
    out.mkdir(parents=True,exist_ok=False);cache=out/'cache';cache.mkdir()
    original=factory/'frozen'/'scene_compact.npz';assert sha(original)==HASH
    train=old_cases(dataset,'train')+pairs(shards/'runway-perspective-train','train',cache)
    val=old_cases(dataset,'validation')+pairs(shards/'runway-perspective-validation','validation',cache)
    baseline=FACT['restore'](original,SPEC);report={'runtime_approved':False,'starting_sha256':HASH,'dataset_sha256':sha(dataset/'dataset.json'),'steps':steps,'train':[v[0] for v in train],'validation_cases':[v[0] for v in val],'models':{'baseline':{'validation':[metrics(baseline,c) for c in val]}}}
    for kind in ('uniform','balanced'):
        model=FACT['restore'](original,SPEC);model.train()
        opt=torch.optim.AdamW(model.parameters(),lr=.0006)
        for i in range(steps):
            _,d,ids=train[i%len(train)];x,y,f,_,_=d
            opt.zero_grad(set_to_none=True);l=loss(model(f,x),d,ids,kind)
            if not torch.isfinite(l):raise ValueError('nonfinite loss')
            l.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step()
        model.eval();weights={k:v.detach().numpy() for k,v in model.state_dict().items()};assert sum(v.size for v in weights.values())==1107 and all(np.isfinite(v).all() for v in weights.values())
        p=out/(kind+'.npz');np.savez_compressed(p,**weights)
        rows=[metrics(model,c) for c in val];report['models'][kind]={'sha256':sha(p),'parameters':1107,'validation':rows,'eligible':eligible(rows,report['models']['baseline']['validation'])}
    choices=[n for n in ('uniform','balanced') if report['models'][n]['eligible']]
    report['selected']=min(choices,key=lambda n:sum(r['mae']+.5*r['temporal'] for r in report['models'][n]['validation'])) if choices else None
    dump(out/'frozen.json',report)
    blind=pairs(shards/'runway-perspective-test','test',cache)+pairs(shards/'runway-perspective-head','test',cache)
    result={'selected':report['selected'],'runtime_approved':False,'models':{'identity':[metrics(None,c) for c in blind],'baseline':[metrics(baseline,c) for c in blind]}}
    for n in ('uniform','balanced'):
        p=out/(n+'.npz');assert sha(p)==report['models'][n]['sha256']
        result['models'][n]=[metrics(FACT['restore'](p,SPEC),c) for c in blind]
    result['independent_gate_pass']=bool(report['selected'] and eligible(result['models'][report['selected']],result['models']['baseline']))
    dump(out/'blind.json',result)
    import shutil
    shutil.rmtree(cache)
    print('perspective_training_json='+json.dumps({'frozen':report,'blind':result},allow_nan=False),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('dataset','shards','factory','out'):a.add_argument(n,type=Path)
    a.add_argument('--steps',type=int,default=240);x=a.parse_args();assert 1<=x.steps<=10000;run(x.dataset,x.shards,x.factory,x.out,x.steps)
