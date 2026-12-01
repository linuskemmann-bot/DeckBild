"""HDR-specific scalar luminance model fit in actual scRGB bridge domain.
Previously inspected HDR renders are development only. No runtime promotion.
"""
import argparse,json,hashlib,runpy,zipfile,tempfile
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
H=runpy.run_path(str(HERE/'hdr-presentation-quality.py'))
P=runpy.run_path(str(HERE/'prepare_tensors.py'))
T=runpy.run_path(str(HERE/'train-presentation.py'))
LUMA=H['LUMA']
clip=H['clip']
def prepare(x,y,mask,idx,exposure):
    src=x*exposure;target=y*exposure
    h,w=src.shape[:2];lh,lw=h//4,w//4
    valid=np.isfinite(src).all(2)&(src>=0).all(2)&(src<=65504).all(2)
    safe=np.where(valid[...,None],src,0);mapped=H['code'](safe)
    low=mapped.reshape(lh,4,lw,4,3).mean((1,3)).astype('f2').astype('f4')
    low_valid=valid.reshape(lh,4,lw,4).all((1,3))
    pad=np.pad(low,((1,1),(1,1),(0,0)),mode='edge');vm=np.pad(low_valid,1,mode='edge')
    f=np.concatenate([pad[j:j+lh,i:i+lw] for j in range(3) for i in range(3)],-1).reshape(-1,27)-.5
    rv=np.logical_and.reduce([vm[j:j+lh,i:i+lw] for j in range(3) for i in range(3)])
    pad=np.pad(mapped,((1,1),(1,1),(0,0)),mode='edge');vm=np.pad(valid,1,mode='edge')
    edge=np.maximum.reduce([np.max(np.abs(pad[j:j+h,i:i+w]-mapped),-1) for j in range(3) for i in range(3)])
    near=np.logical_and.reduce([vm[j:j+h,i:i+w] for j in range(3) for i in range(3)])
    old=H['dec'](mapped)@LUMA;peak=safe.max(2)
    gate=clip((.18-edge)/.12)*clip(old/.025)*clip((12.5-peak)/8.5)*near*(old>=.002)*(peak<12.5)
    yy,xx=np.indices((h,w),dtype='f4');u=(xx+.5)*lw/w-.5;v=(yy+.5)*lh/h-.5
    ix=np.floor(u).astype(int);iy=np.floor(v).astype(int);fx=u-ix;fy=v-iy
    ids=[];ws=[]
    for j in range(2):
      for i in range(2):
        qx=np.clip(ix+i,0,lw-1);qy=np.clip(iy+j,0,lh-1)
        wt=(fx if i else 1-fx)*(fy if j else 1-fy)*np.exp(-np.sum((mapped-low[qy,qx])**2,-1)/.0128)*rv[qy,qx]
        ids.append((qy*lw+qx).ravel());ws.append(wt.ravel())
    ids=np.stack(ids,1);ws=np.stack(ws,1).astype('f4');total=ws.sum(1)
    ws/=np.maximum(total[:,None],1e-8)
    gate=gate.ravel()*clip(total/.25)*(total>1e-8)
    regions={k:(mask&(idx==i)).ravel() for i,k in enumerate(['skin_proxy','fabric','leather','metal','floor'],1)}
    regions['background']=(~mask).ravel()
    pools=[np.flatnonzero(r) for r in regions.values() if r.any()]
    sx=src.reshape(-1,3);ty=target.reshape(-1,3)
    # Exposure-normalized error objective; avoid bright samples dominating.
    norm=np.maximum(np.maximum(np.abs(sx).max(1),np.abs(ty).max(1)),.1)
    identity=np.abs(sx-ty)/norm[:,None]
    penalty=np.where(mask.ravel(),.15,5.).astype('f4')+np.where(idx.ravel()==5,.7,0.).astype('f4')+np.where(identity.mean(1)<.015,2.,0.).astype('f4')
    return dict(src=sx,target=ty,code=mapped.reshape(-1,3),old=old.ravel(),gate=gate,features=f,ids=ids,ws=ws,regions=regions,pools=pools,norm=norm,penalty=penalty,shape=(h,w))
def predict(a,params,ix,cap,grad=False):
    W,b,V,c=params
    f=a['features'][a['ids'][ix]];hidden=np.maximum(f@W+b,0);z=hidden@V+c
    raw=np.clip(z,-.15,.15).astype('f2').astype('f4')
    residual=(raw*a['ws'][ix]).sum(1)
    code=a['code'][ix]+residual[:,None];bounded=clip(code)
    nxt=H['dec'](bounded)@LUMA;old=np.maximum(a['old'][ix],.002)
    g=nxt/old-1;gain=1+np.clip(g,-cap,cap)*a['gate'][ix]
    x=a['src'][ix];out=x*gain[:,None]
    if not grad:return out
    y=a['target'][ix];norm=a['norm'][ix,None]
    err=(out-y)/norm;baseline=np.abs(x-y)/norm
    excess=np.maximum(np.abs(err)-baseline-.002,0.)
    der=err+a['penalty'][ix,None]*(out-x)/norm+4.*excess*np.sign(err)
    dg=2*np.mean(der*x/norm,axis=1)/len(ix)
    dg*=(np.abs(g)<cap)*a['gate'][ix]
    derivative=np.where(bounded<=.04045,1/12.92,2.4/1.055*((bounded+.055)/1.055)**1.4)
    dr=dg*((derivative*((code>0)&(code<1)))@LUMA)/old
    dz=dr[:,None]*a['ws'][ix]*(np.abs(z)<.15)
    dh=dz[...,None]*V*(hidden>0)
    return [f.reshape(-1,27).T@dh.reshape(-1,12),dh.sum((0,1)),(hidden*dz[...,None]).sum((0,1)),np.asarray(dz.sum(),dtype='f4')]
def fit(train,seed,cap):
    rng=np.random.default_rng(seed)
    params=[rng.normal(0,.06,(27,12)).astype('f4'),np.zeros(12,'f4'),rng.normal(0,.002,12).astype('f4'),np.zeros((),'f4')]
    m=[np.zeros_like(p) for p in params];v=[np.zeros_like(p) for p in params]
    for t in range(1,6001):
      a=train[rng.integers(len(train))];pools=a['pools']
      ix=np.concatenate([rng.choice(p,max(1,256//len(p))) for p in pools])
      for p,mm,vv,g in zip(params,m,v,predict(a,params,ix,cap,True)):
        mm*=.9;mm+=.1*g;vv*=.999;vv+=.001*g*g
        p-=.00015*(mm/(1-.9**t))/(np.sqrt(vv/(1-.999**t))+1e-8)
    return params
def evaluate(items,models):
    cases=[]
    for a in items:
      x=a['src'];target=a['target'];ix=np.arange(len(x))
      out={'identity':x}
      for n,(cap,params) in models.items():
        out[n]=np.concatenate([predict(a,params,j,cap) for j in np.array_split(ix,max(1,len(ix)//4096))])
        assert np.isfinite(out[n]).all()
        w=T['flatten'](params);h,ww=a['shape']
        ref,_=H['render'](x.reshape(h,ww,3),w,cap)
        np.testing.assert_allclose(out[n],ref.reshape(-1,3),atol=.0005,rtol=.001)
        np.testing.assert_array_equal(out[n][a['gate']==0],x[a['gate']==0])
      cases.append({r:{n:float(np.abs(v[mask]-target[mask]).mean()) for n,v in out.items()} for r,mask in a['regions'].items() if mask.any()})
    ratios={}
    for c in cases:
      for r,s in c.items():
        for n,v in s.items():ratios.setdefault(r,{}).setdefault(n,[]).append(v/max(s['identity'],1e-8))
    return cases,{r:{n:float(np.mean(v)) for n,v in s.items()} for r,s in ratios.items()}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('archive',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    a.output.mkdir(exist_ok=True,parents=True)
    items={}
    with zipfile.ZipFile(a.archive) as z,tempfile.TemporaryDirectory() as tmp:
      for seed in (1621,1747,1867):
        root=Path(tmp)/str(seed);root.mkdir()
        def copy(name):
          suffix=f'hdr-material-{seed}/{name}';paths=[n for n in z.namelist() if n==suffix or n.endswith('/'+suffix)]
          assert len(paths)==1,(suffix,paths)
          f=root/name;f.write_bytes(z.read(paths[0]));return f
        m=json.loads(copy('manifest.json').read_text())
        paths=[copy(n+'.exr') for n in ('input','target')]
        for n,path in zip(('input','target'),paths):
          assert hashlib.sha256(path.read_bytes()).hexdigest()==m['files'][n]['sha256']
        x,y=[P['read_exr'](v,'ViewLayer') for v in paths]
        check=P['prepare'](x,y,(m['height'],m['width']))
        items[seed]=[prepare(x['rgb'],y['rgb'],check['valid'],check['object_index'],e) for e in (.5,1.,2.,4.)]
    train=items[1621]+items[1747];val=items[1867]
    models={f'cap_{cap:.2f}_{seed}':(cap,fit(train,seed,cap)) for cap,seed in ((.04,2031),(.08,2032),(.08,2033))}
    cases,summary=evaluate(val,models)
    decisions={}
    regions=['skin_proxy','fabric','leather','floor']
    for n,(cap,params) in models.items():
      improvement=float(np.mean([1-summary[r][n] for r in regions]))
      worst=max(s[n]/max(s['identity'],1e-8)-1 for c in cases for r,s in c.items() if r!='background')
      critical=all(summary[r][n]<=1.02 for r in ('floor','metal'))
      decisions[n]={'mean_material_improvement':improvement,'worst_region_regression':float(worst),'floor_metal_no_regression':bool(critical),
        'development_gate':bool(improvement>=.05 and worst<=.15 and critical)}
      w=T['flatten'](params);assert w.shape==(375,) and np.isfinite(w).all()
      (a.output/(n+'.json')).write_text(json.dumps({'weights':w.tolist(),'parameters':375,'cap':cap,'encoding':'scRGB','sha256':hashlib.sha256(w.astype('<f4').tobytes()).hexdigest(),'runtime_approved':False},indent=2)+'\n')
    report={'development_only':True,'train_seeds':[1621,1747],'validation_seed':1867,'cases':cases,'summary':summary,'decisions':decisions,
      'limitations':'Previously seen linear renders, one validation scene and four exposures; no new face, PQ, display, true motion or game proof; no runtime promotion.'}
    (a.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
