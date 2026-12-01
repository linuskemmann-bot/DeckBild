"""Independent two-resolution student. Existing material renders are development
data, not blind evidence. Train local and coarse branches jointly; same guided
reconstruction for all candidates. No NVIDIA weights, runtime or GPU timing.
"""
import argparse, hashlib, json, runpy, zipfile
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
LOAD=runpy.run_path(str(HERE/'mixed-appearance-study.py'))['load']
FACTOR=4

def area(x,f):
    h,w=x.shape[:2]
    if h%f or w%f:raise ValueError("fixture extent must divide by scale")
    return x.reshape(h//f,f,w//f,f,*x.shape[2:]).mean((1,3)).astype('f4')

def patch(x):
    h,w=x.shape[:2];p=np.pad(x,((1,1),(1,1),(0,0)),mode='edge')
    return np.concatenate([p[j:j+h,i:i+w] for j in range(3) for i in range(3)],-1).reshape(-1,27)-.5

def links(h,w,ch,cw):
    yy,xx=np.indices((h,w),dtype='f4')
    u=(xx+.5)*cw/w-.5;v=(yy+.5)*ch/h-.5
    i=np.floor(u).astype('i4');j=np.floor(v).astype('i4');fx=u-i;fy=v-j
    ids=[];ws=[]
    for dy in range(2):
        for dx in range(2):
            ids.append((np.clip(j+dy,0,ch-1)*cw+np.clip(i+dx,0,cw-1)).ravel())
            ws.append(((fx if dx else 1-fx)*(fy if dy else 1-fy)).ravel())
    return np.stack(ids,-1),np.stack(ws,-1).astype('f4')

def prepare(d):
    h,w=d['meta']['source']['height'],d['meta']['source']['width']
    x=d['x'].reshape(h,w,3);y=d['y'].reshape(h,w,3)
    if not np.isfinite(x).all() or x.min()<0 or x.max()>1 or y.min()<0 or y.max()>1:raise ValueError("not SDR code data")
    mask=d['mask'].reshape(h,w);idx=d['idx'].reshape(h,w)
    low=area(x,FACTOR).astype('f2').astype('f4');lh,lw=low.shape[:2]
    coarse=area(low,2).astype('f2').astype('f4')
    ids,ws=links(lh,lw,*coarse.shape[:2])
    coverage=area(mask,FACTOR).ravel()
    pools=[np.flatnonzero(area(mask&(idx==i),FACTOR).ravel()>.75) for i in range(1,6)]
    pools.append(np.flatnonzero(coverage<.01));pools=[p for p in pools if len(p)]
    if not pools:raise ValueError("empty sampling pools")
    return dict(d=d,low=low,f=patch(low),coarse=patch(coarse),ids=ids,ws=ws,
        target=area(y-x,FACTOR).reshape(-1,3),coverage=coverage,pools=pools)

def init(width,context,seed):
    r=np.random.default_rng(seed)
    W=r.normal(0,.08,(27,width)).astype('f4');b=np.zeros(width,'f4')
    U=r.normal(0,.08,(27,context)).astype('f4');a=np.zeros(context,'f4')
    V=r.normal(0,.03,(width+context,3)).astype('f4');c=np.zeros(3,'f4')
    return [W,b,U,a,V,c]

def forward(a,p,indices=None):
    W,b,U,c,V,d=p
    f=a['f'] if indices is None else a['f'][indices]
    fine=np.maximum(f@W+b,0)
    if U.shape[1]:
        ids=a['ids'] if indices is None else a['ids'][indices]
        ws=a['ws'] if indices is None else a['ws'][indices]
        if indices is None:
            # One context evaluation per coarse pixel, then bilinear feature expansion.
            coarse=np.maximum(a['coarse']@U+c,0)[ids]
        else:
            coarse=np.maximum(a['coarse'][ids]@U+c,0)
        mixed=np.concatenate([fine,(coarse*ws[...,None]).sum(1)],-1)
    else:
        coarse=None;mixed=fine
    return mixed@V+d,fine,coarse,mixed

def fit(train,width,context,seed,steps):
    p=init(width,context,seed);r=np.random.default_rng(seed+100)
    mom=[np.zeros_like(v) for v in p];var=[np.zeros_like(v) for v in p]
    for t in range(1,steps+1):
        a=train[r.integers(len(train))];pools=a['pools']
        i=np.concatenate([r.choice(pool,max(1,192//len(pools))) for pool in pools])
        o,h,g,z=forward(a,p,i);target=a['target'][i];W,b,U,c,V,d=p
        penalty=np.where(np.max(np.abs(target),axis=1,keepdims=True)<.005,2.,0.)*np.where(a['coverage'][i,None]>.75,1.,2.)
        e=(2*((o-target)+penalty*o)/o.size).astype('f4')
        dz=e@V.T;dh=dz[:,:width]*(h>0)
        if context:
            dg=dz[:,None,width:]*a['ws'][i,:,None]*(g>0)
            cf=a['coarse'][a['ids'][i]]
            gu=cf.reshape(-1,27).T@dg.reshape(-1,context);gc=dg.sum((0,1))
        else:
            gu=np.zeros_like(U);gc=np.zeros_like(c)
        grads=[a['f'][i].T@dh,dh.sum(0),gu,gc,z.T@e,e.sum(0)]
        for v,m,q,grad in zip(p,mom,var,grads):
            m*=.9;m+=.1*grad;q*=.999;q+=.001*grad*grad
            v-=.0015*(m/(1-.9**t))/(np.sqrt(q/(1-.999**t))+1e-8)
    return p

def reconstruct(a,p):
    d=a['d'];h,w=d['meta']['source']['height'],d['meta']['source']['width'];x=d['x'].reshape(h,w,3);mask=d['mask'].reshape(h,w)
    low=a['low'];lh,lw=low.shape[:2]
    residual=np.clip(forward(a,p)[0],-.15,.15).reshape(lh*lw,3).astype('f2').astype('f4')
    ids,ws=links(h,w,lh,lw)
    src=x.reshape(-1,3);colors=low.reshape(-1,3)[ids];r=residual[ids]
    bil=(ws[...,None]*r).sum(1);bilcolor=(ws[...,None]*colors).sum(1)
    weights=ws*np.exp(-np.sum((src[:,None]-colors)**2,axis=-1)/.0128)
    total=weights.sum(1);guided=(weights[...,None]*r).sum(1)/np.maximum(total[:,None],1e-8)*np.clip(total[:,None]/.25,0,1)
    pad=np.pad(mask,1,mode='edge');n=sum(pad[j:j+h,i:i+w].astype('f4') for j in range(3) for i in range(3)).ravel()
    gate=mask.ravel()*np.clip((n-4)/5,0,1)
    fast=(n==9)&(np.sum((src-bilcolor)**2,axis=-1)<=.0025)
    delta=np.where(fast[:,None],bil,guided)*gate[:,None]
    pred=np.clip(src+delta,0,1)
    np.testing.assert_array_equal(pred[~d['mask']],src[~d['mask']])
    if not np.isfinite(pred).all():raise ValueError("nonfinite prediction")
    return pred

def metrics(a,p):
    d=a['d'];x=d['x'];y=d['y'];out=reconstruct(a,p);mask=d['mask'];idx=d['idx']
    regions={name:mask&(idx==i) for i,name in enumerate(['skin_proxy','fabric','leather','metal','floor'],1)}
    regions['foreground']=mask;regions['background']=~mask
    result={}
    for name,r in regions.items():
        if r.any():
            baseline=float(np.abs(x[r]-y[r]).mean());mae=float(np.abs(out[r]-y[r]).mean())
            result[name]={'pixels':int(r.sum()),'identity_mae':baseline,'model_mae':mae,'mean_change':float(np.abs(out[r]-x[r]).mean())}
    return result,out

def phase(a,p):
    d=a['d'];h,w=d['meta']['source']['height'],d['meta']['source']['width'];x=d['x'].reshape(h,w,3)
    orig=(reconstruct(a,p)-d['x']).reshape(h,w,3)
    values=[];p99=[]
    for dy,dx in ((0,1),(1,0),(2,2),(3,3),(4,4)):
        # Shift the entire fixture including masks and target; compare interior only.
        shift=lambda v:np.roll(v.reshape(h,w,*v.shape[1:]),(dy,dx),(0,1)).reshape(v.shape)
        moved={**d,'x':shift(d['x']),'y':shift(d['y']),'mask':shift(d['mask']),'idx':shift(d['idx'])}
        pred=(reconstruct(prepare(moved),p)-moved['x']).reshape(h,w,3)
        err=np.abs(pred[24+dy:h-24+dy,24+dx:w-24+dx]-orig[24:h-24,24:w-24])
        values.append(float(err.mean()));p99.append(float(np.quantile(err,.99)))
    return {'mean':float(np.mean(values)),'worst_p99':max(p99),'cases':len(values)}

def payload(p):
    flat=np.concatenate([v.ravel() for v in p]).astype('<f4')
    return {'architecture':'local 3x3 ReLU + coarse 3x3 ReLU and bilinear feature merge + RGB residual',
        'local_width':p[0].shape[1],'coarse_width':p[2].shape[1],'parameters':len(flat),
        'weights':flat.tolist(),'sha256':hashlib.sha256(flat.tobytes()).hexdigest(),'runtime_approved':False}

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('archive',type=Path);parser.add_argument('output',type=Path);parser.add_argument('--steps',type=int,default=3000);a=parser.parse_args()
    a.output.mkdir(exist_ok=False,parents=True)
    seeds=(1103,1229,1357,1481)
    with zipfile.ZipFile(a.archive) as z:
        def unique(seed):
            suffix=f'robust-holdout-{seed}/pair.npz';found=[n for n in z.namelist() if n==suffix or n.endswith('/'+suffix)]
            if len(found)!=1:raise ValueError(f'expected unique scene {seed}')
            return found[0].rsplit('/',1)[0]
        data=[LOAD(z,unique(seed),'material') for seed in seeds]
    if len({d['meta']['source']['scene_sha256'] for d in data})!=4:raise ValueError("scene overlap")
    items=[prepare(d) for d in data];train=items[:2];validation=items[2];dev=items[3]
    variants={'local12':(12,0),'local15':(15,0),'multiscale12x8':(12,8)}
    report={'development_only':True,'train_seeds':list(seeds[:2]),'validation_seed':seeds[2],'development_seed':seeds[3],
        'factor':FACTOR,'steps_per_run':a.steps,'variants':{},'runtime_approved':False,
        'limitations':'Previously seen material assets only; no new blind scenes, face identity, motion, HDR or physical GPU measurement.'}
    d=dev['d'];h,w=d['meta']['source']['height'],d['meta']['source']['width'];images=[d['x']]
    for name,(width,context) in variants.items():
        runs=[]
        for seed in (2027,2028):
            p=fit(train,width,context,seed,a.steps);v,_=metrics(validation,p)
            runs.append((v['foreground']['model_mae'],seed,p,v))
        _,seed,p,v=min(runs,key=lambda z:z[0])
        score,out=metrics(dev,p);shift=phase(dev,p);pack=payload(p)
        # Excludes pooling, interpolation, bias, relu and composition.
        mac=27*width+27*context/4+3*(width+context)
        report['variants'][name]={'selected_seed':seed,'validation_trials':[{'seed':s,'foreground_mae':m} for m,s,_,_ in runs],
            'parameters':pack['parameters'],'nominal_mac_per_low_pixel':mac,'validation':v,'development':score,'phase':shift}
        (a.output/(name+'.json')).write_text(json.dumps(pack,indent=2,allow_nan=False))
        images.append(out)
    images.append(d['y'])
    report['comparison_columns']=['source',*variants,'target']
    report['selected_by_validation']=min(report['variants'],key=lambda name:report['variants'][name]['validation']['foreground']['model_mae'])
    Image.fromarray(np.uint8(np.clip(np.concatenate([v.reshape(h,w,3) for v in images],axis=1),0,1)*255+.5)).save(a.output/'comparison.png')
    (a.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print("multiscale_development_json="+json.dumps(report,allow_nan=False),flush=True)

if __name__=='__main__':main()
