"""Development-only leave-one-view-out experiment on one licensed head identity.
No independent subject test; never promote these weights to a runtime release.
"""
import argparse
import json
from pathlib import Path
import numpy as np


def load(path):
    with np.load(path,allow_pickle=False) as d:
        x=d['input'].astype(np.float32);y=d['target'].astype(np.float32)
        mask=d['valid'];meta=json.loads(str(d['metadata'].item()))
    if meta['asset_id']!='infinite-head-scan' or meta['split']!='train':
        raise ValueError('only attributed head-scan development data allowed')
    if x.shape!=y.shape or x.ndim!=3 or x.shape[-1]!=3 or mask.shape!=x.shape[:2] or mask.dtype!=np.bool_:
        raise ValueError('bad pair shapes')
    if not mask.any() or mask.all() or not all(np.isfinite(a).all() and (a>=0).all() and (a<=1).all() for a in (x,y)):
        raise ValueError('invalid color or mask')
    def features(stride):
        h,w=x.shape[:2]
        p=np.pad(x,((stride,stride),(stride,stride),(0,0)),mode='edge')
        return np.concatenate([p[j*stride:j*stride+h,i*stride:i*stride+w] for j in range(3) for i in range(3)],axis=-1).reshape(-1,27)-.5
    local=features(1);wide=features(4)
    return dict(name=path.parent.name,x=x.reshape(-1,3),y=y.reshape(-1,3),mask=mask.ravel(),local=local,multiscale=np.concatenate([local,wide],axis=1),meta=meta)


def train(data,mode,seed=2026,steps=2200):
    rng=np.random.default_rng(seed);n=data[0][mode].shape[1];width=12
    w=rng.normal(0,.08,(n,width)).astype(np.float32);b=np.zeros(width,np.float32)
    v=rng.normal(0,.04,(width,3)).astype(np.float32);c=np.zeros(3,np.float32)
    params=[w,b,v,c];m=[np.zeros_like(p) for p in params];q=[np.zeros_like(p) for p in params]
    pools=[(np.flatnonzero(d['mask']),np.flatnonzero(~d['mask'])) for d in data]
    for t in range(1,steps+1):
        k=rng.integers(len(data));d=data[k];fg,bg=pools[k]
        i=np.concatenate([rng.choice(fg,96),rng.choice(bg,32)])
        f=d[mode][i];target=d['y'][i]-d['x'][i];valid=d['mask'][i,None]
        h=np.maximum(f@w+b,0);o=h@v+c
        penalty=np.where(np.max(np.abs(target),axis=1,keepdims=True)<.005,2.,0.)*np.where(valid,1.,2.)
        e=(2*((o-target)+penalty*o)/o.size).astype(np.float32)
        dh=(e@v.T)*(h>0);grads=[f.T@dh,dh.sum(0),h.T@e,e.sum(0)]
        for p,a,z,g in zip(params,m,q,grads):
            a*=.9;a+=.1*g;z*=.999;z+=.001*g*g
            p-=.0015*(a/(1-.9**t))/(np.sqrt(z/(1-.999**t))+1e-8)
    return params


def measure(d,mode,params):
    w,b,v,c=params;x,y=d['x'],d['y'];mask=d['mask']
    pred=np.clip(x+np.clip(np.maximum(d[mode]@w+b,0)@v+c,-.15,.15),0,1)
    if not np.isfinite(pred).all():raise ValueError('nonfinite prediction')
    err0=np.abs(x-y);err1=np.abs(pred-y);unchanged=np.max(np.abs(y-x),axis=1)<.005
    return dict(view=d['name'],foreground_pixels=int(mask.sum()),identity=float(err0.mean()),student=float(err1.mean()),geometry_identity=float(err0[mask].mean()),geometry_student=float(err1[mask].mean()),background_identity=float(err0[~mask].mean()),background_student=float(err1[~mask].mean()),unchanged_change=float(np.abs(pred[unchanged]-x[unchanged]).mean()) if unchanged.any() else None)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('inputs',nargs=4,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
    data=[load(path) for path in a.inputs]
    if len({d['name'] for d in data})!=4 or len({d['meta']['source']['scene_sha256'] for d in data})!=4:
        raise ValueError('expected four distinct views/scenes')
    report={'development_only':True,'identity_count':1,'method':'leave-one-view-out, no subject holdout','steps_per_fold':2200,'models':{}}
    for mode,n in [('local',27),('multiscale',54)]:
        folds=[]
        for i,d in enumerate(data):
            params=train([x for j,x in enumerate(data) if j!=i],mode,2026+i)
            folds.append(measure(d,mode,params))
        mean={k:float(np.mean([f[k] for f in folds])) for k in ('identity','student','geometry_identity','geometry_student','background_identity','background_student')}
        report['models'][mode]={'parameters':n*12+12+36+3,'macs_per_pixel':n*12+36,'folds':folds,'mean':mean}
    with a.output.open('x') as f:json.dump(report,f,indent=2,allow_nan=False)
    print(json.dumps(report,indent=2,allow_nan=False))

if __name__=='__main__':main()
