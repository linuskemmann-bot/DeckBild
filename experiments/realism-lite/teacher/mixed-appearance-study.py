"""Fixed-cost mixed appearance development experiment on verified CI NPZ archives.
Existing test scenes have been inspected; these are development checks, not blind tests.
"""
import argparse, io, json, zipfile
from pathlib import Path
import numpy as np

def load(z, name, family):
    with np.load(io.BytesIO(z.read(name+'/pair.npz')),allow_pickle=False) as d:
        x=d['input'].astype(np.float32);y=d['target'].astype(np.float32);m=d['valid'];idx=d['object_index'];meta=json.loads(str(d['metadata'].item()))
    if x.shape!=y.shape or x.shape[:2]!=m.shape or idx.shape!=m.shape or m.dtype!=np.bool_ or not np.isfinite(x).all() or not np.isfinite(y).all():raise ValueError('invalid tensors')
    h,w=x.shape[:2];p=np.pad(x,((1,1),(1,1),(0,0)),mode='edge');f=np.concatenate([p[j:j+h,i:i+w] for j in range(3) for i in range(3)],axis=-1).reshape(-1,27)-.5
    m=m.ravel();idx=idx.ravel();regions=[m&(idx==i) for i in range(1,6)] if family=='material' else [m];regions.append(~m)
    pools=[np.flatnonzero(r) for r in regions if r.any()]
    return dict(name=name,family=family,x=x.reshape(-1,3),y=y.reshape(-1,3),f=f,mask=m,idx=idx,pools=pools,meta=meta)

def fit(data,steps=4000):
    rng=np.random.default_rng(2027);w=rng.normal(0,.08,(27,12)).astype('f4');b=np.zeros(12,'f4');v=rng.normal(0,.04,(12,3)).astype('f4');c=np.zeros(3,'f4');params=[w,b,v,c];m=[np.zeros_like(p) for p in params];q=[np.zeros_like(p) for p in params]
    families={k:[d for d in data if d['family']==k] for k in sorted({d['family'] for d in data})}
    for t in range(1,steps+1):
        ds=list(families.values())[rng.integers(len(families))];d=ds[rng.integers(len(ds))];pools=d['pools'];i=np.concatenate([rng.choice(p, max(1,128//len(pools))) for p in pools]);f=d['f'][i];target=d['y'][i]-d['x'][i];h=np.maximum(f@w+b,0);o=h@v+c
        penalty=np.where(np.max(np.abs(target),axis=1,keepdims=True)<.005,2.,0.)*np.where(d['mask'][i,None],1.,2.)
        e=(2*((o-target)+penalty*o)/o.size).astype('f4');dh=(e@v.T)*(h>0);grads=[f.T@dh,dh.sum(0),h.T@e,e.sum(0)]
        for p,a,z,g in zip(params,m,q,grads):
            a*=.9;a+=.1*g;z*=.999;z+=.001*g*g;p-=.0015*(a/(1-.9**t))/(np.sqrt(z/(1-.999**t))+1e-8)
    return params

def metrics(data,models):
    out={}
    for d in data:
        x,y,m,idx=d['x'],d['y'],d['mask'],d['idx'];preds={'identity':x}
        for name,(w,b,v,c) in models.items():preds[name]=np.clip(x+np.clip(np.maximum(d['f']@w+b,0)@v+c,-.15,.15),0,1)
        regions={'head':m} if d['family']=='head' else {k:m&(idx==i) for i,k in enumerate(['skin_proxy','fabric','leather','metal','floor'],1)};regions['background']=~m
        for key,r in regions.items():
            if not r.any():continue
            bucket=out.setdefault(key,{'pixels':0,**{n:0. for n in preds}});bucket['pixels']+=int(r.sum())
            for name,p in preds.items():bucket[name]+=float(np.abs(p[r]-y[r]).sum()/3)
    for bucket in out.values():
        for k in list(bucket):
            if k!='pixels':bucket[k]/=bucket['pixels']
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('materials',type=Path);p.add_argument('heads',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    with zipfile.ZipFile(a.materials) as z:materials=[load(z,f'material-{i}','material') for i in (11,22,33,44,55)]
    with zipfile.ZipFile(a.heads) as z:heads=[load(z,f'view-{i}','head') for i in range(4)]
    train=[d for d in materials if d['meta']['split']=='train'];assert len(train)==2 and all(d['meta']['asset_id']=='infinite-head-scan' for d in heads)
    assert len({d['meta']['source']['scene_sha256'] for d in materials+heads})==9
    models={'material_only':fit(train),'joint':fit(train+heads[:3])}
    report={'development_only':True,'parameters':375,'macs_per_pixel':360,'steps_per_model':4000,'train_materials':[d['name'] for d in train],'train_head_views':[d['name'] for d in heads[:3]],'evaluated_materials':['material-44','material-55'],'evaluated_head_views':['view-3'],'material_validation':metrics([materials[2]],models),'material_development':metrics(materials[3:],models),'head_development':metrics(heads[3:],models),'limitation':'Same head identity; existing material and head views inspected previously, not blind held-out evaluation. No runtime weights exported.'}
    a.output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
