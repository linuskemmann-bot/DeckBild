"""Lighting/transport conditioning ablation, synthetic renderer settings only.
No FFX field is misrepresented as a game quality hint. Test labels are derived
from declared source settings, not from target pixels. Never auto-enable.
"""
import argparse,json,math
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
from residual_context_train import Model as Previous, restore as restore_previous, target_coefficients
from quality_ladder_train import FACT, ladder, rows, gate, image
from prepare_tensors import prepare, read_exr
from sequence_dataset import sha
from reference_replay import dump
PROFILES={'both':(1.,1.),'transport':(1.,0.),'softness':(0.,1.),'medium':(2./3.,.45/.92),'target':(0.,0.)}
# Diffuse bounce deficit relative to target=6, light radius deficit relative
# to target=1. These are known render settings, not an image-derived oracle.
def hints(manifest,level):
    p=manifest['profiles'][level];a=manifest['appearance_profiles'][level]
    t=(6-p['diffuse_bounces'])/6
    s=(1-a['area_size_factor'])/.92
    assert np.allclose((t,s),PROFILES[level],rtol=0,atol=1e-6)
    return float(t),float(s)
def load(root,split):
    result=[];receipts=[];families=set()
    for path in sorted(root.glob('**/manifest.json')):
        m=json.loads(path.read_text());assert m['schema']==3 and m['split']==split and m['license']=='CC0-1.0'
        assert set(m['quality_ladder'])==set(PROFILES) and m['appearance_teacher']
        h,w=m['height'],m['width'];assert (h,w)==(160,256)
        raw={}
        for n in PROFILES:
            q=path.parent/(n+'.exr');r=m['files'][n];assert r['file']==q.name and q.stat().st_size==r['bytes'] and sha(q)==r['sha256']
            raw[n]=read_exr(q,'ViewLayer')
        families.add(m['asset_id'].rsplit('-',1)[0])
        receipts.append({'scene':m['asset_id'],'manifest_sha256':sha(path),'inputs':{n:m['files'][n]['sha256'] for n in PROFILES}})
        for n in PROFILES:
            v=prepare(raw['both' if n=='target' else n],raw['target'],(h,w))
            x=v['target'] if n=='target' else v['input'];y=v['target']
            f=np.zeros((1,h,w,11),'f4');f[0,...,:3]=x;f[0,...,3]=np.log1p(v['depth'])/4;f[0,...,10]=v['valid']
            result.append(((m['asset_id']+'-'+n,(image(x[None]),image(y[None]),image(f),[],[]),torch.from_numpy(v['object_index'][None].copy())),hints(m,n)))
    assert result
    return result,families,receipts
def old(root,split):
    out=[]
    c,_,_=ladder(root,split)
    for v in c:
        n=v[0].rsplit('-',1)[-1];out.append((v,PROFILES[{'low':'both','medium':'medium','identity':'target'}[n]]))
    return out
class Conditioned(FACT['Model']):
    def __init__(self,mode):
        super().__init__(13,16,2,2)
        assert mode in ('blind','conditioned','gated');self.mode=mode
        for b,k in zip(self.body,(1,4)):b.depth.dilation=(k,k);b.depth.padding=(k,k)
    def residual(self,f,h):
        if self.mode=='blind':h=(0.,0.)
        q=torch.as_tensor(h,dtype=f.dtype,device=f.device).view(1,2,1,1).expand(f.shape[0],2,f.shape[2],f.shape[3])
        low=F.avg_pool2d(torch.cat((f,q),1),2,2)
        r=.1*torch.tanh(self.out(self.body(F.relu(self.stem(low)))))
        return r*max(h) if self.mode=='gated' else r
    def forward(self,f,x,h):
        # Missing or unverified runtime hints must bypass, not guess.
        if h is None:return x
        if len(h)!=2 or not all(math.isfinite(v) and 0<=v<=1 for v in h):return x
        return (x+F.interpolate(self.residual(f,h),size=x.shape[-2:],mode='bilinear',align_corners=False)).clamp(0,1)
def restore(path,mode):
    m=Conditioned(mode)
    with np.load(path,allow_pickle=False) as z:m.load_state_dict({k:torch.from_numpy(z[k]) for k in z.files},strict=True)
    return m.eval()
def init_from(m,prior):
    state=prior.state_dict();s=m.state_dict()
    for k in s:
        if k=='stem.weight':
            s[k].zero_();s[k][:,:11]=state[k]
        else:s[k].copy_(state[k])
    m.load_state_dict(s)
def measure(model,cases,conditioned=False):
    out=[]
    for c,h in cases:
        wrap=(lambda f,x:model(f,x,h)) if conditioned else model
        rr=rows(wrap,[c])[0];rr['source_hint']=h;out.append(rr)
    return out
def profile_summary(r):
    return {n:{'n':len(v),'mae':sum(x['mae'] for x in v)/len(v),'identity':sum(x['identity'] for x in v)/len(v)} for n in PROFILES if (v:=[x for x in r if x['case'].rsplit('-',1)[-1]==n])}
def train(fresh,v6,v7,previous,out,steps):
    torch.manual_seed(23190);torch.set_num_threads(2);torch.use_deterministic_algorithms(True,warn_only=True)
    out.mkdir(parents=True,exist_ok=False)
    t,tf,tr=load(fresh/'light-factorial-train','train')
    v,vf,vr=load(fresh/'light-factorial-validation','validation');assert not tf&vf
    train=t+old(v6/'render-train','train')+old(v7/'render-train','train')
    # Previous validation is a regression set; only the new independent
    # development scenes decide selection in this controlled experiment.
    validation=v
    targets={c[0]:target_coefficients(c[1]) for c,h in train};assert len(targets)==len(train)
    priorpath=previous/'direct_context.npz';assert sha(priorpath)=='d40282dbb5aa6d02b0e3faa17aa269843cddae10872d5842eb2561cfaaca1811'
    prior=restore_previous(priorpath,(1,4))
    report={'runtime_approved':False,'synthetic_hints_only':True,'steps':steps,'fresh_train':tr,'fresh_validation':vr,'models':{},'prior_validation':measure(prior,v)}
    schedule=np.random.default_rng(23190).integers(0,len(train),size=steps)
    for mode in ('blind','conditioned','gated'):
        torch.manual_seed(23190);model=Conditioned(mode);init_from(model,prior);model.train();opt=torch.optim.AdamW(model.parameters(),lr=.0008)
        for i in schedule:
            c,h=train[int(i)];name,d,ids=c;x,y,f,_,_=d;target=targets[name]
            opt.zero_grad(set_to_none=True);r=model.residual(f,h);p=(x+F.interpolate(r,size=x.shape[-2:],mode='bilinear',align_corners=False)).clamp(0,1)
            err=(p-y).abs().mean(1);groups=[err[ids==k].mean() for k in torch.unique(ids) if (ids==k).sum()>=32]
            mat=torch.stack(groups).mean() if groups else err.mean()
            coeff=(torch.sqrt((r-target).square()+1e-6)-.001)*(1+2*(target.abs()/.05).clamp(0,1))
            loss=.65*err.mean()+.35*mat+.6*coeff.mean()
            assert torch.isfinite(loss);loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step()
        model.eval();weights={k:x.detach().numpy() for k,x in model.state_dict().items()};assert sum(x.size for x in weights.values())==1139 and all(np.isfinite(x).all() for x in weights.values())
        path=out/(mode+'.npz');np.savez_compressed(path,**weights)
        rr=measure(model,validation,True);report['models'][mode]={'sha256':sha(path),'parameters':1139,'validation':rr,'gate':gate(rr)}
    eligible=[n for n in report['models'] if report['models'][n]['gate']['passed']]
    report['selected']=min(eligible,key=lambda n:sum(r['mae'] for r in report['models'][n]['validation'])) if eligible else None
    dump(out/'frozen.json',report)
    b,bf,br=load(fresh/'light-factorial-test','test');assert not bf&(tf|vf)
    result={'selected':report['selected'],'runtime_approved':False,'actual_game_hints_available':False,'temporal_evidence':False,'fresh_test':br,'models':{}}
    models={'identity':None,'prior':prior}
    for mode in report['models']:
        p=out/(mode+'.npz');assert sha(p)==report['models'][mode]['sha256'];models[mode]=restore(p,mode)
    for mode,model in models.items():
        cond=mode in report['models'];rr=measure(model,b,cond);r={'rows':rr,'summary':profile_summary(rr),'gate':gate(rr)}
        if cond:
            with torch.no_grad():
                missing=[];wrong=[]
                for c,h in b:
                    n,d,_=c;x,y,f,_,_=d;missing.append(torch.equal(model(f,x,None),x))
                    if max(h)==0:wrong.append(float((model(f,x,(1.,1.))-x).abs().mean()))
                r['missing_hint_exact']=all(missing);r['wrong_hint_target_mae']=wrong
        result['models'][mode]=r
    result['independent_still_gate_pass']=bool(report['selected'] and result['models'][report['selected']]['gate']['passed'])
    dump(out/'blind.json',result)
    print('light_conditioning_json='+json.dumps({'frozen':report,'blind':result},allow_nan=False),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('fresh','v6','v7','previous','out'):a.add_argument(n,type=Path)
    a.add_argument('--steps',type=int,default=1000);x=a.parse_args();assert 1<=x.steps<=10000;train(x.fresh,x.v6,x.v7,x.previous,x.out,x.steps)
