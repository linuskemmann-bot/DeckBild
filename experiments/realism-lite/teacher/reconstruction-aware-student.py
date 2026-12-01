"""Train against reconstructed full-resolution color, not only pooled target.
All optimization/selection uses already-known scenes. Separate frozen holdout
job renders new seeds AFTER candidate packages have been emitted.
"""
import argparse,json,runpy,zipfile,hashlib
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
M=runpy.run_path(str(HERE/'multiscale-context-student.py'))

def attach(d):
    a=M['prepare'](d);h,w=d['meta']['source']['height'],d['meta']['source']['width']
    ids,ws=M['links'](h,w,*a['low'].shape[:2]);src=d['x']
    colors=a['low'].reshape(-1,3)[ids];bil=(ws[...,None]*colors).sum(1)
    weights=ws*np.exp(-np.sum((src[:,None]-colors)**2,axis=-1)/.0128)
    total=weights.sum(1)
    mask=d['mask'].reshape(h,w);pad=np.pad(mask,1,mode='edge')
    n=sum(pad[j:j+h,i:i+w].astype('f4') for j in range(3) for i in range(3)).ravel()
    gate=d['mask']*np.clip((n-4)/5,0,1)
    fast=(n==9)&(np.sum((src-bil)**2,axis=-1)<=.0025)
    coef=np.where(fast[:,None],ws,weights/np.maximum(total[:,None],1e-8)*np.clip(total[:,None]/.25,0,1))*gate[:,None]
    pools=[np.flatnonzero(d['mask']&(d['idx']==i)) for i in range(1,6)]
    a.update(full_ids=ids,coef=coef.astype('f4'),full_pools=[p for p in pools if len(p)])
    return a

def sample_grad(a,p,i,hinge):
    d=a['d'];ids=a['full_ids'][i];coef=a['coef'][i];flat=ids.ravel()
    raw,h,g,z=M['forward'](a,p,flat)
    # Straight-through gradient for FP16 storage, exact clipping derivative.
    r=np.clip(raw,-.15,.15).astype('f2').astype('f4').reshape(-1,4,3)
    x=d['x'][i];y=d['y'][i];pre=x+(coef[...,None]*r).sum(1);out=np.clip(pre,0,1)
    err=out-y;ref=np.abs(x-y)
    # Penalize regression relative to original pixel; strong weight on floor/metal.
    region=np.where(np.isin(d['idx'][i],[4,5]),2.0,1.0).astype('f4')[:,None]
    excess=np.maximum(np.abs(err)-ref-.001,0)
    unchanged=np.where(ref<.005,2.0,0.0).astype('f4')
    e=(2*(err+hinge*region*excess*np.sign(err)+unchanged*(out-x))/err.size).astype('f4')
    e*=((pre>0)&(pre<1))
    e=(e[:,None,:]*coef[...,None]).reshape(-1,3)*((raw>-.15)&(raw<.15))
    W,b,U,c,V,bias=p;width=W.shape[1];context=U.shape[1]
    dz=e@V.T;dh=dz[:,:width]*(h>0)
    if context:
        dg=dz[:,None,width:]*a['ws'][flat,:,None]*(g>0)
        cf=a['coarse'][a['ids'][flat]]
        gu=cf.reshape(-1,27).T@dg.reshape(-1,context);gc=dg.sum((0,1))
    else:gu=np.zeros_like(U);gc=np.zeros_like(c)
    return [a['f'][flat].T@dh,dh.sum(0),gu,gc,z.T@e,e.sum(0)]

def fit(train,width,context,seed,steps,hinge):
    p=M['init'](width,context,seed);r=np.random.default_rng(seed+100)
    mom=[np.zeros_like(v) for v in p];var=[np.zeros_like(v) for v in p]
    for t in range(1,steps+1):
        a=train[r.integers(len(train))];pools=a['full_pools']
        i=np.concatenate([r.choice(pool,48) for pool in pools])
        for v,m,q,g in zip(p,mom,var,sample_grad(a,p,i,hinge)):
            m*=.9;m+=.1*g;q*=.999;q+=.001*g*g
            v-=.001*(m/(1-.9**t))/(np.sqrt(q/(1-.999**t))+1e-8)
    return p

def score(a,p):
    regions,_=M['metrics'](a,p)
    keys=['skin_proxy','fabric','leather','metal','floor']
    ratios=[regions[k]['model_mae']/max(regions[k]['identity_mae'],1e-8) for k in keys]
    regress=sum(max(0.,regions[k]['model_mae']-regions[k]['identity_mae']-.001) for k in ('floor','metal'))
    return float(np.mean(ratios)+25*regress),regions

def read_old(archive):
    seeds=(1103,1229,1357,1481)
    with zipfile.ZipFile(archive) as z:
        def unique(s):
            suffix=f'robust-holdout-{s}/pair.npz';found=[n for n in z.namelist() if n==suffix or n.endswith('/'+suffix)]
            if len(found)!=1:raise ValueError("missing or duplicate fixture")
            return found[0].rsplit('/',1)[0]
        ds=[M['LOAD'](z,unique(s),'material') for s in seeds]
    if len({d['meta']['source']['scene_sha256'] for d in ds})!=4:raise ValueError('scene collision')
    return [attach(d) for d in ds]

def train(archive,out):
    items=read_old(archive);out.mkdir(exist_ok=False,parents=True)
    candidates={'pooled_local15':(15,0,False),'robust_local15':(15,0,True),'robust_multiscale12x8':(12,8,True)}
    report={'development_only':True,'variants':{},'runtime_approved':False}
    for name,(w,c,robust) in candidates.items():
        trials=[]
        for seed in (2027,2028):
            p=fit(items[:2],w,c,seed,3000,4.) if robust else M['fit'](items[:2],w,c,seed,3000)
            s,r=score(items[2],p);trials.append((s,seed,p,r))
        s,seed,p,v=min(trials,key=lambda x:x[0]);dev,img=M['metrics'](items[3],p)
        phase=M['phase'](items[3],p);pkg=M['payload'](p)
        pkg.update(selected_seed=seed,validation_score=s,trained_on=[1103,1229],selected_on=1357)
        (out/(name+'.json')).write_text(json.dumps(pkg,indent=2,allow_nan=False))
        report['variants'][name]={'validation_score':s,'seed':seed,'validation':v,'development':dev,'phase':phase,'parameters':pkg['parameters'],'sha256':pkg['sha256']}
    report['selected_by_validation']=min(report['variants'],key=lambda n:report['variants'][n]['validation_score'])
    (out/'training-report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print("robust_loss_training_json="+json.dumps(report,allow_nan=False))

def unpack(pkg):
    w,c=pkg['local_width'],pkg['coarse_width'];flat=np.asarray(pkg['weights'],dtype='<f4')
    if hashlib.sha256(flat.tobytes()).hexdigest()!=pkg['sha256'] or pkg['runtime_approved'] is not False:raise ValueError("bad frozen package")
    shapes=[(27,w),(w,),(27,c),(c,),(w+c,3),(3,)]
    sizes=[int(np.prod(s)) for s in shapes];assert sum(sizes)==len(flat)
    return [v.reshape(s) for v,s in zip(np.split(flat,np.cumsum(sizes)[:-1]),shapes)]

def holdout(frozen,root,out):
    out.mkdir(exist_ok=False,parents=True)
    training=json.loads((frozen/'training-report.json').read_text())
    # Model selection is frozen before opening the new scenes.
    names=list(training['variants']);models={}
    for n in names:
        pkg=json.loads((frozen/(n+'.json')).read_text())
        if pkg['sha256']!=training['variants'][n]['sha256']:raise ValueError('model changed')
        models[n]=unpack(pkg)
    report={'selected_by_validation':training['selected_by_validation'],'holdout_seeds':[1847,1973],'scenes':{},'runtime_approved':False}
    import io
    # Reuse the repository's NPZ reader via an in-memory zip, never pickle.
    for seed in report['holdout_seeds']:
        path=root/f'loss-holdout-{seed}'/'pair.npz'
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:z.write(path,'pair/pair.npz')
        with zipfile.ZipFile(b) as z:d=M['LOAD'](z,'pair','material')
        if d['meta']['split']!='test':raise ValueError('not test metadata')
        a=attach(d);h,w=d['meta']['source']['height'],d['meta']['source']['width']
        images=[d['x']];results={}
        for n,p in models.items():
            r,img=M['metrics'](a,p);ph=M['phase'](a,p)
            results[n]={'regions':r,'phase':ph}
            images.append(img)
        images.append(d['y'])
        Image.fromarray(np.uint8(np.clip(np.concatenate([v.reshape(h,w,3) for v in images],1),0,1)*255+.5)).save(out/f'comparison-{seed}.png')
        report['scenes'][str(seed)]={'scene_sha256':d['meta']['source']['scene_sha256'],'models':results}
    report['columns']=['source',*names,'target']
    report['gates']={}
    for n in names:
        rs=[x['models'][n] for x in report['scenes'].values()]
        report['gates'][n]=all(r['regions']['foreground']['model_mae']<r['regions']['foreground']['identity_mae'] and all(r['regions'][k]['model_mae']<=r['regions'][k]['identity_mae']+.001 for k in ('floor','metal')) and r['phase']['mean']<=.003 and r['phase']['worst_p99']<=.025 for r in rs)
    (out/'holdout-report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print("robust_loss_holdout_json="+json.dumps(report,allow_nan=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='mode',required=True)
    t=sub.add_parser('train');t.add_argument('archive',type=Path);t.add_argument('output',type=Path)
    h=sub.add_parser('holdout');h.add_argument('frozen',type=Path);h.add_argument('scenes',type=Path);h.add_argument('output',type=Path)
    a=p.parse_args()
    if a.mode=='train':train(a.archive,a.output)
    else:holdout(a.frozen,a.scenes,a.output)
