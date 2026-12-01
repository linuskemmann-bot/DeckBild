"""Robust presentation training with pixel regression penalty and grid-phase stability.
The formerly held-out materials are now development data, not blind evidence.
No new runtime inputs or weights promoted.
"""
import argparse,json,runpy,zipfile,hashlib
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
T=runpy.run_path(str(HERE/'train-presentation.py'))
S=runpy.run_path(str(HERE/'presentation-strength-study.py'))

def attach(d):
    a=T['prepare'](d)
    e=np.mean(np.abs(d['x']-d['y']),axis=1)
    weights=np.ones(len(e),dtype='f4')
    for pool in d['pools']:
        scale=max(float(e[pool].mean()),.012)
        weights[pool]=np.clip(.035/scale,.5,2.5)
    a['region_weight']=weights
    return a

def gradients(a,params,indices,cap,hinge):
    W,b,V,c=params
    f=a['patches'][a['ids'][indices]]
    hidden=np.maximum(f@W+b,0);z=hidden@V+c
    raw=np.clip(z,-.15,.15).astype('f2').astype('f4')
    g=(raw*a['ws'][indices]).sum(1)/a['denom'][indices]
    bounded=np.clip(g,-cap,cap)*a['gate'][indices]
    gain=np.minimum(bounded,a['headroom'][indices])
    d=a['d'];x=d['x'][indices];y=d['y'][indices]
    out=x*(1+gain[:,None]);err=out-y
    # Training labels are not required at runtime. Penalize unnecessary edits
    # to every near-correct pixel, with additional floor/background protection.
    identity_error=np.abs(x-y)
    penalty=np.where(d['mask'][indices],.15,6.).astype('f4')
    if d['family']=='material':
        penalty+=np.where(d['idx'][indices]==5,.7,0.).astype('f4')
    penalty+=np.where(identity_error.mean(1)<.012,2.,0.).astype('f4')
    excess=np.maximum(np.abs(err)-identity_error-.002,0.)
    derivative=err+penalty[:,None]*(out-x)+hinge*excess*np.sign(err)
    dg=2*np.mean(derivative*x,axis=1)*a['region_weight'][indices]/len(indices)
    dg*=((bounded<a['headroom'][indices])&(np.abs(g)<cap))*a['gate'][indices]/a['denom'][indices]
    dz=dg[:,None]*a['ws'][indices]*(np.abs(z)<.15)
    dh=dz[...,None]*V*(hidden>0)
    return [f.reshape(-1,27).T@dh.reshape(-1,12),dh.sum((0,1)),(hidden*dz[...,None]).sum((0,1)),np.asarray(dz.sum(),dtype='f4')]

def fit(train,seed,cap,hinge,steps=6000):
    rng=np.random.default_rng(seed)
    params=[rng.normal(0,.06,(27,12)).astype('f4'),np.zeros(12,'f4'),rng.normal(0,.003,12).astype('f4'),np.zeros((),'f4')]
    m=[np.zeros_like(p) for p in params];v=[np.zeros_like(p) for p in params]
    for t in range(1,steps+1):
        a=train[rng.integers(len(train))];pools=a['d']['pools']
        ix=np.concatenate([rng.choice(p,max(1,256//len(p))) for p in pools])
        for p,mm,vv,g in zip(params,m,v,gradients(a,params,ix,cap,hinge)):
            mm*=.9;mm+=.1*g;vv*=.999;vv+=.001*g*g
            p-=.00025*(mm/(1-.9**t))/(np.sqrt(vv/(1-.999**t))+1e-8)
    return params

def full(a,model):
    ix=np.arange(len(a['d']['x']))
    return np.concatenate([S['predict'](a,model,i) for i in np.array_split(ix,max(1,len(ix)//4096))])

def phase_metrics(items,models):
    # Synthetic exact pixel shifts. No temporal history, motion vectors,
    # disocclusions, camera rotations or generated frames are simulated.
    result={name:{'mean':[],'p99':[],'max':[]} for name in models}
    for a in items:
        d=a['d'];h,w=d['meta']['source']['height'],d['meta']['source']['width']
        x=d['x'].reshape(h,w,3)
        base={n:(full(a,m)-d['x']).reshape(h,w,3) for n,m in models.items()}
        for dy,dx in ((0,1),(0,2),(0,3),(1,0),(2,0),(3,0),(1,1)):
            padded=np.pad(x,((4,4),(4,4),(0,0)),mode='edge')
            moved=padded[4-dy:4-dy+h,4-dx:4-dx+w].copy()
            b=T['prepare']({**d,'x':moved.reshape(-1,3)})
            for n,m in models.items():
                delta=(full(b,m)-b['d']['x']).reshape(h,w,3)
                err=np.abs(delta[8+dy:h-8+dy,8+dx:w-8+dx]-base[n][8:h-8,8:w-8])
                result[n]['mean'].append(float(err.mean()))
                result[n]['p99'].append(float(np.quantile(err,.99)))
                result[n]['max'].append(float(err.max()))
    return {n:{'shift_cases':len(r['mean']),'mean':float(np.mean(r['mean'])),
        'worst_p99':max(r['p99']),'maximum':max(r['max']),
        'synthetic_gate':bool(np.mean(r['mean'])<=.003 and max(r['p99'])<=.025)} for n,r in result.items()}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for n in ('materials','heads','pbr','independent','previous_holdout','output'):parser.add_argument(n,type=Path)
    a=parser.parse_args();a.output.mkdir(exist_ok=True,parents=True)
    load=runpy.run_path(str(HERE/'mixed-appearance-study.py'))['load']
    def read(path,names,fam):
        with zipfile.ZipFile(path) as z:
            return [attach(load(z,n,fam)) for n in names]
    old=read(a.materials,['material-11','material-22'],'material')+read(a.heads,[f'view-{i}' for i in range(3)],'head')
    # Artifact may have a common-root prefix. Resolve each named pair exactly once.
    with zipfile.ZipFile(a.previous_holdout) as z:
        def unique(suffix):
            names=[n for n in z.namelist() if n==suffix or n.endswith('/'+suffix)]
            assert len(names)==1,(suffix,names)
            return names[0]
        extra=[attach(load(z,unique(f'blind-material-{seed}/pair.npz').rsplit('/',1)[0],'material')) for seed in (608,731,862,947)]
        frozen=json.loads(z.read(unique('cap_0.08.json')))
    raw=np.asarray(frozen['weights'],dtype='<f4')
    assert raw.shape==(375,) and hashlib.sha256(raw.tobytes()).hexdigest()=='872bba1ee5a3332651c55014a665d463aafadc579dcdf43160a90161b4e23c15'
    frozen_params=[raw[:324].reshape(12,27).T,raw[324:336],raw[336:348],raw[372]]
    assert np.array_equal(T['flatten'](frozen_params),raw)
    train=old+extra[:3]
    validation=read(a.materials,['material-33'],'material')+read(a.heads,['view-3'],'head')+extra[3:]
    development=read(a.pbr,['pbr-66','pbr-77'],'material')+read(a.independent,[f'renders/view-{i}' for i in range(4)],'head')
    ids=[v['d']['meta']['source']['scene_sha256'] for v in train+validation+development]
    assert len(set(ids))==len(ids)
    models={'previous_8pct':(.08,frozen_params,None)}
    for cap,hinge,seed in ((.04,2.,2027),(.08,2.,2028),(.08,5.,2029)):
        models[f'robust_{cap:.2f}_{hinge:g}_{seed}']=(cap,fit(train,seed,cap,hinge),None)
    scores=S['evaluate'](validation,models)
    selected=min((n for n in models if n!='previous_8pct'),key=lambda n:S['score'](scores,n))
    evaluation=S['evaluate'](development,models)
    # Test phase stability on development images, not newly blind sequences.
    phase=phase_metrics(validation+development,models)
    for name in models:
        cap,params,_=models[name];w=T['flatten'](params)
        assert w.shape==(375,) and np.isfinite(w).all()
        (a.output/(name+'.json')).write_text(json.dumps({'parameters':375,'weights':w.tolist(),'cap':cap,'sha256':hashlib.sha256(w.astype('<f4').tobytes()).hexdigest(),'runtime_approved':False},indent=2)+'\n')
    decisions={}
    regions=['skin_proxy','fabric','leather','floor']
    for name in models:
        improvement=float(np.mean([1-evaluation[r]['mae'][name]/max(evaluation[r]['mae']['identity'],1e-8) for r in regions]))
        q={'material_improvement':improvement,
           'floor_metal_head_no_regression':all(evaluation[r]['mae'][name]<=evaluation[r]['mae']['identity']+.001 for r in ['floor','metal','head']),
           'background_mean_change':evaluation['background']['changed'][name],
           'phase_gate':phase[name]['synthetic_gate']}
        q['development_gate']=bool(improvement>=.05 and q['floor_metal_head_no_regression'] and q['background_mean_change']<=.003 and q['phase_gate'])
        decisions[name]=q
    report={'development_only':True,'selected_by_validation':selected,'validation':scores,
        'development_evaluation':evaluation,'grid_phase':phase,'decisions':decisions,
        'limitations':'All datasets previously inspected. Former holdout now partially used for training. Synthetic integer translations only, no true camera motion or HDR. No automatic runtime promotion.'}
    (a.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
