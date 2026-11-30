"""Development-only equal-MAC geometry feature ablation; not a runtime model."""
import argparse, io, json, zipfile, runpy
from pathlib import Path
import numpy as np


def features(d, depth, normal):
    h,w=depth.shape;m=d['mask'].reshape(h,w)
    if normal.shape!=(h,w,3) or not np.isfinite(normal).all() or not np.isfinite(depth[m]).all() or (depth[m]<=0).any():raise ValueError('invalid geometry')
    normal=normal/np.maximum(np.linalg.norm(normal,axis=-1,keepdims=True),1e-6)
    def neighbors(a):
        p=np.pad(a,((1,1),(1,1))+((0,0),)*(a.ndim-2),mode='edge')
        return [p[j:j+h,i:i+w] for j in range(3) for i in range(3)]
    zs=neighbors(depth);ns=neighbors(normal);ms=neighbors(m)
    z=np.maximum(depth,1e-6)
    def slope(a,b):return np.where(m&ms[a]&ms[b],np.clip((zs[b]-zs[a])/z/.1,-1,1),0)
    def similarity(a,b):return np.where(m&ms[a]&ms[b],np.clip(1-np.sum(ns[a]*ns[b],axis=-1),0,1),0)
    local=sum(similarity(4,i) for i in (0,1,2,3,5,6,7,8))/8
    geo=np.stack([slope(3,5),slope(1,7),similarity(3,5),similarity(1,7),local,np.mean(ms,axis=0)-.5],axis=-1).reshape(-1,6).astype('f4')
    geo[~d['mask']]=0
    return geo

def fit(data,width,seed,steps=4000):
    rng=np.random.default_rng(seed);dim=data[0]['f'].shape[1]
    w=rng.normal(0,.08,(dim,width)).astype('f4');b=np.zeros(width,'f4');v=rng.normal(0,.04,(width,3)).astype('f4');c=np.zeros(3,'f4');params=[w,b,v,c];m=[np.zeros_like(p) for p in params];q=[np.zeros_like(p) for p in params]
    families={k:[d for d in data if d['family']==k] for k in sorted({d['family'] for d in data})}
    for t in range(1,steps+1):
        ds=list(families.values())[rng.integers(len(families))];d=ds[rng.integers(len(ds))];pools=d['pools'];i=np.concatenate([rng.choice(p,max(1,128//len(pools))) for p in pools]);f=d['f'][i];target=d['y'][i]-d['x'][i];h=np.maximum(f@w+b,0);o=h@v+c
        penalty=np.where(np.max(np.abs(target),axis=1,keepdims=True)<.005,2.,0.)*np.where(d['mask'][i,None],1.,2.)
        e=(2*((o-target)+penalty*o)/o.size).astype('f4');dh=(e@v.T)*(h>0);grads=[f.T@dh,dh.sum(0),h.T@e,e.sum(0)]
        for p,a,z,g in zip(params,m,q,grads):
            a*=.9;a+=.1*g;z*=.999;z+=.001*g*g;p-=.0015*(a/(1-.9**t))/(np.sqrt(z/(1-.999**t))+1e-8)
    return params

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('materials',type=Path);p.add_argument('heads',type=Path);p.add_argument('pbr',type=Path);p.add_argument('independent',type=Path);p.add_argument('output',type=Path);p.add_argument('--base',type=Path,default=Path(__file__).with_name('mixed-appearance-study.py'));a=p.parse_args()
    base=runpy.run_path(str(a.base))
    def read(archive,names,family):
        with zipfile.ZipFile(archive) as z:
            out=[]
            for name in names:
                d=base['load'](z,name,family)
                with np.load(io.BytesIO(z.read(name+'/pair.npz')),allow_pickle=False) as t:d['g']=features(d,t['depth'],t['normal'])
                out.append(d)
        return out
    m=read(a.materials,[f'material-{i}' for i in (11,22,33)],'material');h=read(a.heads,[f'view-{i}' for i in range(4)],'head');t=read(a.pbr,[f'pbr-{i}' for i in (66,77)],'material');u=read(a.independent,[f'renders/view-{i}' for i in range(4)],'head')
    train=m[:2]+h[:3];assert all(d['meta']['split']=='train' for d in train);assert all(d['meta']['split']=='test' for d in t+u);assert all(d['meta']['asset_id']=='artec-head-independent' for d in u)
    assert len({d['meta']['source']['scene_sha256'] for d in m+h+t+u})==13
    variants={'rgb12':(12,False),'rgb10':(10,False),'geometry10':(10,True)};groups={'procedural_validation':m[2:]+h[3:],'external_pbr_development':t,'independent_head_development':u}
    def inputs(d,geo):return dict(d,f=np.concatenate([d['f'],d['g']],axis=1) if geo else d['f'])
    def score(data,params,geo):
        accum={}
        for d in data:
            x,y,mask,idx=d['x'],d['y'],d['mask'],d['idx'];w,b,v,c=params;f=inputs(d,geo)['f'];r=np.clip(np.maximum(f@w+b,0)@v+c,-.15,.15)
            s=d['meta']['source'];hh,ww=s['height'],s['width'];mm=mask.reshape(hh,ww);pad=np.pad(mm,1,mode='edge');n=sum(pad[j:j+hh,i:i+ww].astype('f4') for j in range(3) for i in range(3));gate=(mm*np.clip((n-4)/5,0,1)).reshape(-1,1)
            pred=np.clip(x+r*gate,0,1);np.testing.assert_array_equal(pred[~mask],x[~mask]);regions={'head':mask} if d['family']=='head' else {k:mask&(idx==i) for i,k in enumerate(['skin_proxy','fabric','leather','metal','floor'],1)};regions['background']=~mask
            for name,region in regions.items():
                if not region.any():continue
                q=accum.setdefault(name,[0,0.,0.]);q[0]+=int(region.sum());q[1]+=float(np.abs(x[region]-y[region]).sum()/3);q[2]+=float(np.abs(pred[region]-y[region]).sum()/3)
        return {k:{'pixels':n,'identity':a/n,'model':b/n} for k,(n,a,b) in accum.items()}
    result={}
    for name,(width,geo) in variants.items():
        dim=33 if geo else 27;runs=[]
        for seed in (2027,2028,2029):
            model=fit([inputs(d,geo) for d in train],width,seed);runs.append({'seed':seed,'groups':{k:score(v,model,geo) for k,v in groups.items()}})
        result[name]={'parameters':dim*width+width+width*3+3,'macs_per_pixel':dim*width+width*3,'runs':runs,'mean':{g:{k:{'identity':runs[0]['groups'][g][k]['identity'],'model_mean':float(np.mean([r['groups'][g][k]['model'] for r in runs])),'model_min':min(r['groups'][g][k]['model'] for r in runs),'model_max':max(r['groups'][g][k]['model'] for r in runs)} for k in runs[0]['groups'][g]} for g in groups}}
    out={'development_only':True,'steps_per_run':4000,'extra_features':['relative horizontal depth slope','relative vertical depth slope','horizontal normal disagreement','vertical normal disagreement','mean local normal disagreement','valid neighborhood fraction'],'variants':result,'limitations':'Previously viewed assets, full-res CPU, privileged geometry and validity taper; no runtime geometry acquisition, extra feature cost not included in MAC count, no weights exported.'}
    a.output.write_text(json.dumps(out,indent=2,allow_nan=False)+'\n');print(json.dumps({k:{'parameters':v['parameters'],'macs':v['macs_per_pixel'],'mean':v['mean']} for k,v in result.items()},indent=2))
if __name__=='__main__':main()
