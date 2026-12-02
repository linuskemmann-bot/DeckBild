"""Guard-aware fine-tuning with frozen phase9 comparator and new blind clips.
No test scene is used for training or selection. Existing gates unchanged;
selection adds a development-only temporal headroom requirement.
"""
import argparse,json
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
from residual_context_train import restore
from robust_temporal import Guard,evaluate,stats,seq_cases,fresh_cases,risk_loss
from temporal_refine import newcases,HASH
from quality_ladder_train import FACT,gate,identity_copy
from light_conditioning import load
from sequence_dataset import sha
from reference_replay import dump
def newclips(root,split):
    result=[]
    for p in sorted(root.glob('finetune-light-*/dataset')):
        m=json.loads((p/'dataset.json').read_text())
        if m['clips'][0]['split']==split:result+=seq_cases(p,split,True)
    assert len(result)==2
    return result+[identity_copy(c) for c in result]
def objective(model,base,c,weight):
    _,d,ids=c;x,y,f,idx,mask=d
    pred=Guard(model,.1,False)(f,x)
    a,t=FACT['BASE']['losses'](pred,x,y,idx,mask)
    _,it=FACT['BASE']['losses'](x,x,y,idx,mask)
    worst,quiet,_=risk_loss(pred,d,ids)
    with torch.no_grad():old=base(f,x)
    # Train against deployed guarded output rather than the unguarded model.
    # Preserve useful learned correction with a light trust-region penalty.
    return a+.8*t+weight*F.relu(t-it-.0001)+worst+.35*quiet+.15*(pred-old).abs().mean()
def run(dataset,light,prior,refine,fresh,weights,out,steps):
    torch.manual_seed(26190);torch.set_num_threads(2);torch.use_deterministic_algorithms(True,warn_only=True)
    out.mkdir(parents=True,exist_ok=False)
    path=weights/'risk.npz';assert sha(path)==HASH
    base=Guard(restore(path,(1,4)),.1,False)
    static=[c for c,h in load(light/'train','train')[0]]
    temporal=seq_cases(dataset,'train')
    groups=[static,temporal,[identity_copy(c) for c in temporal]]
    val=[c for c,h in load(light/'validation','validation')[0]]+seq_cases(dataset,'validation')+fresh_cases(prior,'validation')+newcases(refine,'validation')+newclips(fresh,'validation')
    schedule=np.random.default_rng(26190).integers(0,2**31-1,size=steps)
    models={'baseline':base};report={'runtime_approved':False,'starting_sha256':HASH,'steps':steps,'training_cases':[c[0] for g in groups for c in g],'validation_cases':[c[0] for c in val],'models':{}}
    for name,w in [('guard_control',0.),('temporal_margin',3.),('temporal_strong',8.)]:
        model=restore(path,(1,4));model.train();opt=torch.optim.AdamW(model.parameters(),lr=.0002)
        for i,k in enumerate(schedule):
            g=groups[i%3];c=g[int(k)%len(g)]
            opt.zero_grad(set_to_none=True);l=objective(model,base,c,w)
            assert torch.isfinite(l);l.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step()
        model.eval();a={k:v.detach().numpy() for k,v in model.state_dict().items()};assert sum(v.size for v in a.values())==1107 and all(np.isfinite(v).all() for v in a.values())
        p=out/(name+'.npz');np.savez_compressed(p,**a);models[name]=Guard(model,.1,False);report['models'][name]={'sha256':sha(p),'parameters':1107,'temporal_excess_weight':w}
    report['models']['baseline']={'sha256':HASH,'parameters':1107}
    for name,m in models.items():
        rr=evaluate(m,val);r=report['models'][name]
        r.update({'validation':rr,'gate':gate(rr),'stats':stats(rr)})
        r['headroom_pass']=r['stats']['max_temporal_delta']<=.00025
    eligible=[n for n in models if report['models'][n]['gate']['passed'] and report['models'][n]['headroom_pass']]
    report['selected']=min(eligible,key=lambda n:sum(r['mae']+.5*r['temporal'] for r in report['models'][n]['validation'])) if eligible else None
    dump(out/'frozen.json',report)
    b=newclips(fresh,'test')
    reg=[c for c,h in load(light/'test','test')[0]]+seq_cases(dataset,'test')+fresh_cases(prior,'test')+newcases(refine,'test')
    result={'selected':report['selected'],'runtime_approved':False,'models':{}}
    for name,m in models.items():
        if name!='baseline':assert sha(out/(name+'.npz'))==report['models'][name]['sha256']
        rr=evaluate(m,b);r=evaluate(m,reg)
        result['models'][name]={'fresh':rr,'fresh_stats':stats(rr),'fresh_gate':gate(rr),'regression':r,'regression_stats':stats(r),'regression_gate':gate(r)}
    n=report['selected']
    result['all_quality_gates_pass']=bool(n and result['models'][n]['fresh_gate']['passed'] and result['models'][n]['regression_gate']['passed'])
    dump(out/'blind.json',result)
    print('guarded_finetune_json='+json.dumps({'frozen':report,'blind':result},allow_nan=False),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('dataset','light','prior','refine','fresh','weights','out'):a.add_argument(n,type=Path)
    a.add_argument('--steps',type=int,default=600);x=a.parse_args();assert 1<=x.steps<=10000;run(x.dataset,x.light,x.prior,x.refine,x.fresh,x.weights,x.out,x.steps)
