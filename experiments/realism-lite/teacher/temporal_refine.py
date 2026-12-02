"""Frozen phase-9 model. Tune source-only correction attenuation on
development scenes, then evaluate new holdout and all prior regressions.
No weight changes, no test selection, no quality-hint assumptions.
"""
import argparse,json
from pathlib import Path
import numpy as np
import torch
from robust_temporal import Guard,evaluate,stats,seq_cases,fresh_cases
from residual_context_train import restore
from quality_ladder_train import gate,identity_copy
from light_conditioning import load
from sequence_dataset import sha
from reference_replay import dump
HASH='d178ce803441e47c7f4778505d00903c21ad4a2c2e2855f185c943fdbc9877e1'
class Attenuate:
    def __init__(self,m,base,change,missing):
        self.guard=Guard(m,.1,False);self.base=base;self.change=change;self.missing=missing
    def __call__(self,f,x):
        p=self.guard(f,x)
        # Reprojected previous SOURCE RGB, already packed by runtime.
        # No previous corrected frame and no target, no extra history.
        valid=f[:,9:10]==1
        diff=(x-f[:,6:9]).abs().mean(1,keepdim=True)
        a=torch.where(valid,1/(1+self.change*diff),torch.full_like(diff,self.missing))
        # missing=1 preserves reset/still behavior, no guessed history.
        return x+(p-x)*a*self.base
def newcases(root,split):
    result=[]
    for p in sorted(root.glob('refine-light-*/dataset')):
        m=json.loads((p/'dataset.json').read_text())
        if m['clips'][0]['split']==split:result+=seq_cases(p,split,True)
    assert len(result)==2
    return result+[identity_copy(c) for c in result]
def run(dataset,light,prior,fresh,weights,out):
    torch.set_num_threads(2);out.mkdir(parents=True,exist_ok=False)
    path=weights/'risk.npz';assert sha(path)==HASH
    m=restore(path,(1,4))
    val=[c for c,h in load(light/'validation','validation')[0]]+seq_cases(dataset,'validation')+fresh_cases(prior,'validation')+newcases(fresh,'validation')
    options={}
    for b in (1.,.9,.8):
        for c in (0.,2.,6.,12.):
            for missing in (1.,.8):
                name=f'b{b}-c{c}-m{missing}'
                options[name]=Attenuate(m,b,c,missing)
    report={'runtime_approved':False,'model_sha256':HASH,'weights_changed':False,'validation_cases':[c[0] for c in val],'options':{}}
    for n,opt in options.items():
        r=evaluate(opt,val)
        report['options'][n]={'rows':r,'gate':gate(r),'stats':stats(r),'config':[opt.base,opt.change,opt.missing]}
    eligible=[n for n in options if report['options'][n]['gate']['passed']]
    # prefer existing configuration if quality improvement is not demonstrated
    report['selected']=min(eligible,key=lambda n:sum(r['mae']+.5*r['temporal'] for r in report['options'][n]['rows'])) if eligible else None
    dump(out/'frozen.json',report)
    b=newcases(fresh,'test')
    # Prior holdouts are regression only and never select options.
    reg=[c for c,h in load(light/'test','test')[0]]+seq_cases(dataset,'test')+fresh_cases(prior,'test')
    result={'selected':report['selected'],'runtime_approved':False,'model_sha256':HASH,'models':{}}
    for n in sorted({'b1.0-c0.0-m1.0'}|({report['selected']} if report['selected'] else set())):
        opt=options[n];rr=evaluate(opt,b);r=evaluate(opt,reg)
        result['models'][n]={'fresh':rr,'fresh_stats':stats(rr),'fresh_gate':gate(rr),'regression':r,'regression_stats':stats(r),'regression_gate':gate(r)}
    n=report['selected']
    result['all_quality_gates_pass']=bool(n and result['models'][n]['fresh_gate']['passed'] and result['models'][n]['regression_gate']['passed'])
    dump(out/'blind.json',result)
    print('temporal_refinement_json='+json.dumps({'frozen':report,'blind':result},allow_nan=False),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('dataset','light','prior','fresh','weights','out'):a.add_argument(n,type=Path)
    x=a.parse_args();run(x.dataset,x.light,x.prior,x.fresh,x.weights,x.out)
