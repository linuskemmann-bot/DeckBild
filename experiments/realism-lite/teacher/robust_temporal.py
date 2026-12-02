"""No-hint material-risk and temporal robustness experiment.
Source-only model inputs; object labels and targets used only in loss/metrics.
Freeze selection on validation before loading fresh test clips. No release.
"""
import argparse,json
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
from residual_context_train import Model,restore,target_coefficients
from quality_ladder_train import P,FACT,ladder,rows,gate,identity_copy
from light_conditioning import load
from sequence_dataset import sha,validate
from reference_replay import dump
BLIND_SHA='627608081d6dcdbec8540e159736e821817a4efbef099982f54eef8b26644161'
def initialize(path):
    assert sha(path)==BLIND_SHA
    m=Model((1,4))
    with np.load(path,allow_pickle=False) as z:
        state={k:torch.from_numpy(z[k].copy()) for k in z.files}
    state['stem.weight']=state['stem.weight'][:,:11].contiguous()
    m.load_state_dict(state,strict=True);return m.eval()
def seq_cases(root,split,partial=False):
    result=[]
    for c in validate(root,partial=partial)['clips']:
        if c['split']!=split:continue
        d,_=FACT['clip'](root,c,'cpu')
        with np.load(root/c['file'],allow_pickle=False) as z:ids=torch.from_numpy(z['object_index'].copy())
        result.append((c['clip_id'],d,ids))
    assert result
    return result
def fresh_cases(root,split):
    result=[]
    for p in sorted(root.glob('moving-light-*/dataset')):
        m=json.loads((p/'dataset.json').read_text())
        if m['clips'][0]['split']==split:result+=seq_cases(p,split,True)
    assert len(result)==2
    return result+[identity_copy(c) for c in result]
def risk_loss(pred,d,ids):
    x,y,f,idx,mask=d
    a,t=FACT['BASE']['losses'](pred,x,y,idx,mask)
    err=(pred-y).abs().mean(1);orig=(x-y).abs().mean(1)
    excess=[]
    for k in torch.unique(ids):
        maskk=ids==k
        if maskk.sum()>=32:excess.append(F.relu(err[maskk].mean()-orig[maskk].mean()+.0005))
    # Penalize worst protected region directly; do not identify material
    # at inference. Quiet-target penalty is training-only.
    worst=torch.stack(excess).max() if excess else a*0
    quiet=orig<.005
    preserve=(pred-x).abs().mean(1)[quiet].mean() if quiet.any() else a*0
    return worst,preserve,t
class Guard:
    def __init__(self,m,limit,edge):
        self.m=m;self.limit=limit;self.edge=edge
    def __call__(self,f,x):
        residual=F.interpolate(self.m.residual(f),size=x.shape[-2:],mode='bilinear',align_corners=False)
        # Source-only range protection. No material IDs, target, guessed
        # transport deficit, or user profile used. This is a conservative
        # heuristic, not a learned identification of material.
        peak=x.amax(1,keepdim=True);floor=x.amin(1,keepdim=True)
        a=((.98-peak)/.12).clamp(0,1)*((peak-.005)/.035).clamp(0,1)
        if self.edge:
            span=F.max_pool2d(x,3,1,1)-(-F.max_pool2d(-x,3,1,1))
            a=a/(1+4*span.amax(1,keepdim=True))
        cap=self.limit*(.25+.75*(peak-floor+.1).clamp(0,1))
        return (x+residual.clamp(-cap,cap)*a*f[:,10:11]).clamp(0,1)
def evaluate(m,cases):
    r=rows(m,cases)
    # Record actual sequence frame count and avoid interpreting still-only
    # temporal values as evidence of motion robustness.
    for a,c in zip(r,cases):a['frames']=int(c[1][0].shape[0])
    return r
def stats(r):
    non=[x for x in r if x['identity']>1e-6]
    ident=[x for x in r if x['identity']<=1e-6]
    temporal=[x for x in non if x['frames']>1]
    return {'gain_percent':100*(1-sum(x['mae'] for x in non)/sum(x['identity'] for x in non)),
        'worst_material_delta':max((m['mae']-m['identity'] for x in non for m in x['materials'].values()),default=0),
        'max_identity_mae':max((x['mae'] for x in ident),default=0),
        'temporal_cases':len(temporal),'max_temporal_delta':max((x['temporal']-x['identity_temporal'] for x in temporal),default=0)}
def run(dataset,light,previous,fresh,out,steps):
    torch.manual_seed(24190);torch.set_num_threads(2);torch.use_deterministic_algorithms(True,warn_only=True)
    out.mkdir(parents=True,exist_ok=False)
    static_train=[c for c,h in load(light/'train','train')[0]]
    static_val=[c for c,h in load(light/'validation','validation')[0]]
    temporal_train=seq_cases(dataset,'train');temporal_val=seq_cases(dataset,'validation')
    groups=[static_train,temporal_train,[identity_copy(c) for c in temporal_train]]
    targets={c[0]:target_coefficients(c[1]) for g in groups for c in g};assert len(targets)==sum(map(len,groups))
    fresh_val=fresh_cases(fresh,'validation')
    val=static_val+temporal_val+fresh_val
    report={'runtime_approved':False,'uses_renderer_quality_hints':False,'starting_sha256':BLIND_SHA,'steps':steps,'validation_cases':[c[0] for c in val],'models':{},'options':{}}
    base=initialize(previous/'blind.npz')
    models={'baseline':base}
    schedule=np.random.default_rng(24190).integers(0,2**31-1,size=steps)
    for name,risk in [('control',0.),('risk',1.),('strong_risk',3.)]:
        model=initialize(previous/'blind.npz');model.train();opt=torch.optim.AdamW(model.parameters(),lr=.0006)
        for i,k in enumerate(schedule):
            g=groups[i%3];c=g[int(k)%len(g)];namec,d,ids=c;x,y,f,idx,mask=d
            opt.zero_grad(set_to_none=True);r=model.residual(f);pred=(x+F.interpolate(r,size=x.shape[-2:],mode='bilinear',align_corners=False)).clamp(0,1)
            err=(pred-y).abs().mean();target=targets[namec]
            coeff=(torch.sqrt((r-target).square()+1e-6)-.001)*(1+2*(target.abs()/.05).clamp(0,1))
            worst,quiet,temp=risk_loss(pred,d,ids)
            loss=err+.5*coeff.mean()+.8*temp+risk*(worst+.35*quiet)
            assert torch.isfinite(loss);loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step()
        model.eval();weights={k:v.detach().numpy() for k,v in model.state_dict().items()};assert sum(v.size for v in weights.values())==1107 and all(np.isfinite(v).all() for v in weights.values())
        p=out/(name+'.npz');np.savez_compressed(p,**weights);report['models'][name]={'sha256':sha(p),'parameters':1107};models[name]=model
    options={}
    for name,m in models.items():
        options[name]=m
        for limit in (.025,.05,.1):
            for edge in (False,True):options[f'{name}-cap{limit}-edge{int(edge)}']=Guard(m,limit,edge)
    for name,m in options.items():
        r=evaluate(m,val);report['options'][name]={'rows':r,'gate':gate(r),'stats':stats(r)}
    eligible=[n for n in options if report['options'][n]['gate']['passed']]
    # Diagnostic best-risk candidate is not a promotion if no eligible option.
    report['selected']=min(eligible,key=lambda n:sum(r['mae']+.5*r['temporal'] for r in report['options'][n]['rows'])) if eligible else None
    report['diagnostic']=min(options,key=lambda n:(sum(not v for v in report['options'][n]['gate']['checks'].values()),sum(r['mae']+.5*r['temporal'] for r in report['options'][n]['rows'])))
    dump(out/'frozen.json',report)
    b=fresh_cases(fresh,'test')
    regression=[c for c,h in load(light/'test','test')[0]]+seq_cases(dataset,'test')
    result={'selected':report['selected'],'diagnostic':report['diagnostic'],'runtime_approved':False,'uses_renderer_quality_hints':False,'models':{}}
    # Evaluate all predeclared bare models plus validation-chosen options only.
    chosen=set(models)|{report['diagnostic']}
    if report['selected']:chosen.add(report['selected'])
    for n in sorted(chosen):
        rr=evaluate(options[n],b);reg=evaluate(options[n],regression)
        result['models'][n]={'fresh':rr,'stats':stats(rr),'gate':gate(rr),'regression':reg,'regression_stats':stats(reg)}
    result['independent_gate_pass']=bool(report['selected'] and result['models'][report['selected']]['gate']['passed'])
    dump(out/'blind.json',result)
    print('robust_temporal_json='+json.dumps({'frozen':report,'blind':result},allow_nan=False),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('dataset','light','previous','fresh','out'):a.add_argument(n,type=Path)
    a.add_argument('--steps',type=int,default=1200);x=a.parse_args();assert 1<=x.steps<=10000;run(x.dataset,x.light,x.previous,x.fresh,x.out,x.steps)
