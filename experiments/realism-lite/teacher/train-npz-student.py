"""Train compact RGB residual student on verified prepared NPZ render pairs.
Requires NumPy; normal mode requires distinct subject assets in all three splits.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np


def load(path):
    with np.load(path,allow_pickle=False) as d:
        x=d['input'].astype(np.float32); y=d['target'].astype(np.float32)
        valid=d['valid']; meta=json.loads(str(d['metadata'].item()))
    if x.ndim!=3 or x.shape[-1]!=3 or x.shape!=y.shape or valid.shape!=x.shape[:2]:
        raise ValueError('bad tensor dimensions')
    if valid.dtype!=np.bool_ or not valid.any(): raise ValueError('invalid geometry mask')
    if not all(np.isfinite(a).all() and (a>=0).all() and (a<=1).all() for a in (x,y)):
        raise ValueError('bad proxy range')
    if meta['split'] not in ('train','validation','test') or not meta['asset_id'].strip():
        raise ValueError('bad split or asset')
    source=meta['source']
    if source['asset_id']!=meta['asset_id'] or source['split']!=meta['split']:
        raise ValueError('inconsistent provenance')
    digest=hashlib.sha256(x.tobytes()+y.tobytes()).hexdigest()
    f=np.lib.stride_tricks.sliding_window_view(np.pad(x,((1,1),(1,1),(0,0)),mode='edge'),(3,3),axis=(0,1))
    f=f.transpose(0,1,3,4,2).reshape(-1,27).copy()-.5
    return dict(x=x.reshape(-1,3),y=y.reshape(-1,3),f=f,valid=valid.ravel(),meta=meta,digest=digest)


def split_check(data):
    assets={}; scenes={}; pixels=set()
    for d in data:
        m=d['meta']; a=m['asset_id'].strip().casefold(); s=m['split']; scene=m['source']['scene_sha256']
        for key,seen in [(a,assets),(scene,scenes)]:
            if key in seen and seen[key]!=s: raise ValueError('asset or scene leakage')
            seen[key]=s
        if d['digest'] in pixels: raise ValueError('duplicate pixel pair')
        pixels.add(d['digest'])
    if set(assets.values())!={'train','validation','test'}: raise ValueError('three distinct asset splits required')


def fit(train,steps=1500,seed=2026,width=12):
    rng=np.random.default_rng(seed)
    w=rng.normal(0,.08,(27,width)).astype(np.float32); b=np.zeros(width,np.float32)
    v=rng.normal(0,.04,(width,3)).astype(np.float32); c=np.zeros(3,np.float32)
    params=[w,b,v,c]; m=[np.zeros_like(p) for p in params]; q=[np.zeros_like(p) for p in params]
    for t in range(1,steps+1):
        d=train[rng.integers(len(train))]; i=rng.integers(len(d['x']),size=128)
        f=d['f'][i]; target=d['y'][i]-d['x'][i]; valid=d['valid'][i,None]
        h=np.maximum(f@w+b,0); o=h@v+c
        # Penalize changes only where teacher itself is nearly unchanged.
        unchanged=np.max(np.abs(target),axis=1,keepdims=True)<.005
        penalty=np.where(unchanged,2.0,0.0)*np.where(valid,1.0,2.0)
        e=2*((o-target)+penalty*o)/o.size; dh=(e@v.T)*(h>0)
        grads=[f.T@dh,dh.sum(0),h.T@e,e.sum(0)]
        for p,a,z,g in zip(params,m,q,grads):
            a*=.9;a+=.1*g;z*=.999;z+=.001*g*g
            p-=.002*(a/(1-.9**t))/(np.sqrt(z/(1-.999**t))+1e-8)
    return params


def metrics(data,params):
    w,b,v,c=params; result=[]
    for d in data:
        x,y=d['x'],d['y']; o=np.maximum(d['f']@w+b,0)@v+c
        pred=np.clip(x+np.clip(o,-.15,.15),0,1)
        unchanged=np.max(np.abs(y-x),axis=1)<.005
        result.append(dict(asset=d['meta']['asset_id'],split=d['meta']['split'],identity=float(np.abs(x-y).mean()),student=float(np.abs(pred-y).mean()),unchanged_pixels=int(unchanged.sum()),unchanged_change=float(np.abs(pred[unchanged]-x[unchanged]).mean()) if unchanged.any() else None))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('inputs',nargs='+',type=Path);p.add_argument('--output',required=True,type=Path);p.add_argument('--steps',type=int,default=1500);p.add_argument('--smoke',action='store_true');a=p.parse_args()
    if not 1<=a.steps<=100000: p.error('invalid step count')
    data=[load(path) for path in a.inputs]
    if a.smoke:
        if len(data)!=1 or data[0]['meta']['asset_id']!='synthetic-ci-fixture' or data[0]['meta']['split']!='train': raise ValueError('smoke only supports the original CI fixture')
        train=data
    else:
        split_check(data);train=[d for d in data if d['meta']['split']=='train']
    params=fit(train,a.steps); report=metrics(data,params)
    payload=dict(architecture='3x3 RGB conv 3->12, ReLU, 1x1 12->3',parameters=375,macs_per_pixel=360,steps=a.steps,smoke_only=a.smoke,metrics=report,weights=[p.tolist() for p in params])
    if a.smoke and not report[0]['student']<report[0]['identity']: raise RuntimeError('fixture fit failed to improve training error')
    with a.output.open('x') as f:json.dump(payload,f,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in payload.items() if k!='weights'},indent=2,allow_nan=False))

if __name__=='__main__':main()
