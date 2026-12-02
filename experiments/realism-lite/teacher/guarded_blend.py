"""Validation-only interpolation of same-initialization guarded CNNs.
Independent fresh test corpus; never select using regression or blind scores.
"""
import argparse,json
from pathlib import Path
import numpy as np
import torch
from residual_context_train import restore
from robust_temporal import Guard,evaluate,stats,seq_cases,fresh_cases
from temporal_refine import newcases,HASH
from guarded_finetune import newclips
from quality_ladder_train import gate,identity_copy
from light_conditioning import load
from sequence_dataset import sha
from reference_replay import dump
CONTROL='b86157fdef9154a7b2ca81607d34a717749fb91e4be604d3dde558bea20c842e'
MARGIN='0757b9dd08f1f7ebc5dbce58fc74fd4d797364f12dd614bb51dfac53f0c8e735'
def newtest(root):
    cases=[]
    for p in sorted(root.glob('blend-light-*/dataset')):cases+=seq_cases(p,'test',True)
    assert len(cases)==2 and len({c[0] for c in cases})==2
    return cases+[identity_copy(c) for c in cases]
def run(dataset,light,prior,refine,finetune,fresh,weights,out):
    torch.set_num_threads(2);out.mkdir(parents=True,exist_ok=False)
    cp=weights/'guard_control.npz';mp=weights/'temporal_margin.npz';assert sha(cp)==CONTROL and sha(mp)==MARGIN
    with np.load(cp,allow_pickle=False) as z:c={k:z[k].copy() for k in z.files}
    with np.load(mp,allow_pickle=False) as z:m={k:z[k].copy() for k in z.files}
    assert set(c)==set(m) and sum(v.size for v in c.values())==1107
    val=[c for c,h in load(light/'validation','validation')[0]]+seq_cases(dataset,'validation')+fresh_cases(prior,'validation')+newcases(refine,'validation')+newclips(finetune,'validation')
    report={'runtime_approved':False,'source_sha256':[CONTROL,MARGIN],'options':{},'validation_cases':[c[0] for c in val]}
    models={}
    for q in (0.,.0625,.125,.1875,.25,.375,.5,.75,1.):
        n=f'blend-{q:g}';path=out/(n+'.npz');a={k:((1-q)*c[k]+q*m[k]).astype('f4') for k in c}
        assert all(np.isfinite(v).all() for v in a.values())
        np.savez_compressed(path,**a);model=Guard(restore(path,(1,4)),.1,False);models[n]=model
        r=evaluate(model,val);st=stats(r);report['options'][n]={'alpha':q,'sha256':sha(path),'parameters':1107,'stats':st,'gate':gate(r),'headroom_pass':st['max_temporal_delta']<=.00025,'rows':r}
    eligible=[n for n in models if report['options'][n]['gate']['passed'] and report['options'][n]['headroom_pass']]
    report['selected']=min(eligible,key=lambda n:sum(r['mae']+.5*r['temporal'] for r in report['options'][n]['rows'])) if eligible else None
    dump(out/'frozen.json',report)
    b=newtest(fresh)
    reg=[c for c,h in load(light/'test','test')[0]]+seq_cases(dataset,'test')+fresh_cases(prior,'test')+newcases(refine,'test')+newclips(finetune,'test')
    result={'selected':report['selected'],'runtime_approved':False,'models':{}}
    for n in sorted({'blend-0','blend-1'}|({report['selected']} if report['selected'] else set())):
        path=out/(n+'.npz');assert sha(path)==report['options'][n]['sha256'];model=Guard(restore(path,(1,4)),.1,False)
        r=evaluate(model,b);rr=evaluate(model,reg)
        result['models'][n]={'fresh':r,'fresh_stats':stats(r),'fresh_gate':gate(r),'regression':rr,'regression_stats':stats(rr),'regression_gate':gate(rr)}
    n=report['selected'];result['all_quality_gates_pass']=bool(n and result['models'][n]['fresh_gate']['passed'] and result['models'][n]['regression_gate']['passed'])
    dump(out/'blind.json',result)
    print('guarded_blend_json='+json.dumps({'frozen':report,'blind':result},allow_nan=False),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('dataset','light','prior','refine','finetune','fresh','weights','out'):a.add_argument(n,type=Path)
    x=a.parse_args();run(x.dataset,x.light,x.prior,x.refine,x.finetune,x.fresh,x.weights,x.out)
