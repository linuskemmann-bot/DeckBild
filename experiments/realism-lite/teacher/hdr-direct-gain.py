"""HDR direct linear gain feasibility study, no runtime integration.
The oracle uses reference pixels ONLY to quantify representational ceilings.
All learned candidates use only input color features at inference.
"""
import argparse,json,hashlib,runpy,tempfile,zipfile
from pathlib import Path
import numpy as np
HERE=Path(__file__).parent
B=runpy.run_path(str(HERE/'train-hdr-expanded.py'))
H=B['H'];P=B['P'];T=B['T']
def pairs(archive,prefix,seeds):
    out=[]
    with zipfile.ZipFile(archive) as z,tempfile.TemporaryDirectory() as tmp:
      for seed in seeds:
        root=Path(tmp)/str(seed);root.mkdir()
        for n in ('manifest.json','input.exr','target.exr'):
          suffix=f'{prefix}-{seed}/{n}'
          found=[v for v in z.namelist() if v==suffix or v.endswith('/'+suffix)]
          assert len(found)==1,(suffix,found)
          (root/n).write_bytes(z.read(found[0]))
        m=json.loads((root/'manifest.json').read_text())
        paths=[root/(n+'.exr') for n in ('input','target')]
        for n,path in zip(('input','target'),paths):
          assert hashlib.sha256(path.read_bytes()).hexdigest()==m['files'][n]['sha256']
        x,y=[P['read_exr'](v,'ViewLayer') for v in paths]
        check=P['prepare'](x,y,(m['height'],m['width']))
        out.append((x['rgb'],y['rgb'],check['valid'],check['object_index']))
    return out
def prepare(pair,exposure,mode):
    a=B['prepare'](*pair,exposure,8.,1.)
    if mode=='axial':
      h,w=a['shape'];lh,lw=h//4,w//4
      low=a['code'].reshape(lh,4,lw,4,3).mean((1,3)).astype('f2').astype('f4')
      pad=np.pad(low,((3,3),(3,3),(0,0)),mode='edge')
      offsets=[(3*y,3*x) if bool(x)!=bool(y) else (y,x) for y in (-1,0,1) for x in (-1,0,1)]
      a['features']=np.concatenate([pad[3+y:3+y+lh,3+x:3+x+lw] for y,x in offsets],-1).reshape(-1,27)-.5
      # Fixture renders must be finite and nonnegative; otherwise the changed
      # receptive field requires a separately recomputed valid-neighbor mask.
      assert np.isfinite(a['src']).all() and (a['src']>=0).all() and (a['src']<=65504).all()
    return a
def direct(a,params,ix,cap,grad=False):
    W,b,V,c=params
    f=a['features'][a['ids'][ix]];hidden=np.maximum(f@W+b,0);z=hidden@V+c
    raw=np.clip(z,-cap,cap).astype('f2').astype('f4')
    # FP16 storage can round .08 or .12 beyond the approved cap.
    # Clamp again after reconstruction, exactly as the eventual shader must.
    residual=np.clip((raw*a['ws'][ix]).sum(1),-cap,cap)
    gain=1+residual*a['gate'][ix]
    x=a['src'][ix];out=x*gain[:,None]
    if not grad:return out
    y=a['target'][ix];norm=a['norm'][ix,None]
    err=(out-y)/norm;baseline=np.abs(x-y)/norm
    excess=np.maximum(np.abs(err)-baseline-.002,0.)
    # Smooth absolute error, aligned more closely with the MAE release gate.
    der=err/np.sqrt(err*err+.0004)+a['penalty'][ix,None]*(out-x)/norm+3.*excess*np.sign(err)
    dg=np.mean(der*x/norm,axis=1)*a['region_weight'][ix]/len(ix)
    mixed=(raw*a['ws'][ix]).sum(1)
    dz=dg[:,None]*a['gate'][ix,None]*a['ws'][ix]*(np.abs(z)<cap)*(np.abs(mixed[:,None])<cap)
    dh=dz[...,None]*V*(hidden>0)
    return [f.reshape(-1,27).T@dh.reshape(-1,12),dh.sum((0,1)),(hidden*dz[...,None]).sum((0,1)),np.asarray(dz.sum(),dtype='f4')]
def fit(train,seed,cap):
    rng=np.random.default_rng(seed)
    params=[rng.normal(0,.06,(27,12)).astype('f4'),np.zeros(12,'f4'),rng.normal(0,.002,12).astype('f4'),np.zeros((),'f4')]
    m=[np.zeros_like(p) for p in params];v=[np.zeros_like(p) for p in params]
    for t in range(1,10001):
      a=train[rng.integers(len(train))];pools=a['pools']
      ix=np.concatenate([rng.choice(p,max(1,256//len(p))) for p in pools])
      for p,mm,vv,g in zip(params,m,v,direct(a,params,ix,cap,True)):
        mm*=.9;mm+=.1*g;vv*=.999;vv+=.001*g*g
        p-=.00015*(mm/(1-.9**t))/(np.sqrt(vv/(1-.999**t))+1e-8)
    return params
def oracle(a,cap):
    # Weighted median of y/x minimizes per-pixel sum |x*g-y|.
    # Bound by actual protection gate; not a deployable method.
    x=a['src'];y=a['target']
    ratio=np.divide(y,x,out=np.ones_like(y),where=x>1e-10)
    order=np.argsort(ratio,axis=1);r=np.take_along_axis(ratio,order,axis=1)
    w=np.take_along_axis(np.where(x>1e-10,x,0),order,axis=1)
    k=(np.cumsum(w,axis=1)<w.sum(1,keepdims=True)*.5).sum(1).clip(0,2)
    g=r[np.arange(len(x)),k]
    limit=cap*a['gate']
    g=np.clip(g,1-limit,1+limit)
    return x*g[:,None]
def full(a,params,cap,fn):
    ix=np.arange(len(a['src']))
    return np.concatenate([fn(a,params,j,cap) for j in np.array_split(ix,max(1,len(ix)//4096))])
def metrics(items,models,previous):
    cases=[]
    for pair,exp in items:
      local=prepare(pair,exp,'local');axial=prepare(pair,exp,'axial')
      x=local['src'];y=local['target']
      outs={'identity':x,'previous':full(local,previous,.06,B['predict']),
            'oracle_08':oracle(local,.08),'oracle_12':oracle(local,.12)}
      for n,(mode,cap,params) in models.items():
        a=local if mode=='local' else axial
        out=full(a,params,cap,direct)
        assert np.isfinite(out).all()
        np.testing.assert_array_equal(out[a['gate']==0],x[a['gate']==0])
        assert np.all(np.abs(out-x)<=np.abs(x)*(cap+1e-6)+1e-7)
        outs[n]=out
      cases.append({r:{n:{'mae':float(np.abs(v[m]-y[m]).mean()),'change':float(np.abs(v[m]-x[m]).mean())} for n,v in outs.items()} for r,m in local['regions'].items() if m.any()})
    return cases
def assess(cases,name):
    regions=['skin_proxy','fabric','leather','floor','metal']
    ratios={r:float(np.mean([c[r][name]['mae']/max(c[r]['identity']['mae'],1e-8) for c in cases])) for r in regions}
    improvement=float(np.mean([1-ratios[r] for r in regions[:-1]]))
    worst=max(c[r][name]['mae']/max(c[r]['identity']['mae'],1e-8)-1 for c in cases for r in regions)
    bg=float(np.mean([c['background'][name]['change'] for c in cases if 'background' in c]))
    critical=all(ratios[r]<=1.02 for r in ('floor','metal','fabric'))
    return {'relative_error':ratios,'mean_material_improvement':improvement,'worst_region_regression':float(worst),'critical_no_regression':bool(critical),'background_mean_change':bg,
        'development_gate':bool(improvement>=.05 and worst<=.15 and critical and bg<=.002)}
def test_fp16_limit():
    # Deliberately saturate all four interpolated taps, including the case
    # where conversion of the exact float32 cap rounds outward to half.
    for cap in (.08,.12):
      a={'features':np.zeros((4,27),'f4'),'ids':np.tile(np.arange(4),(4,1)),
         'ws':np.full((4,4),.25,'f4'),'gate':np.array([1.,.5,0.,1.],'f4'),
         'src':np.array([[1.,2.,4.],[1.,2.,4.],[1.,2.,4.],[.1,.2,.4]],'f4')}
      for sign in (-1,1):
        params=[np.zeros((27,12),'f4'),np.zeros(12,'f4'),np.zeros(12,'f4'),np.asarray(sign,dtype='f4')]
        out=direct(a,params,np.arange(4),cap)
        assert np.all(np.abs(out-a['src'])<=np.abs(a['src'])*(cap+1e-6)+1e-7)
        np.testing.assert_array_equal(out[2],a['src'][2])
        # A half value may round inward as well as outward. The expected
        # saturated value is the smaller magnitude of the exact cap and
        # its stored representation, not necessarily the exact cap.
        stored=float(np.float16(sign*cap))
        bounded=max(-cap,min(cap,stored))
        np.testing.assert_allclose(out,a['src']*(1+bounded*a['gate'][:,None]),atol=1e-6,rtol=0)
        assert np.all(np.abs(out-a['src'])<=np.abs(a['src'])*(cap+1e-6)+1e-7)
    print('direct_gain_fp16_cap_and_exact_bypass=passed')
def main():
    test_fp16_limit()
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('old','expanded','output'):p.add_argument(n,type=Path)
    a=p.parse_args();a.output.mkdir(exist_ok=True,parents=True)
    old=pairs(a.old,'hdr-material',(1621,1747,1867))
    data=pairs(a.expanded,'hdr-expanded',(3109,3251,3373,3491,3613,3733))
    with zipfile.ZipFile(a.expanded) as z:
      names=[n for n in z.namelist() if n=='expanded_2043.json' or n.endswith('/expanded_2043.json')]
      assert len(names)==1
      m=json.loads(z.read(names[0]))
    w=np.asarray(m['weights'],dtype='<f4')
    assert m['cap']==.06 and hashlib.sha256(w.tobytes()).hexdigest()==m['sha256']
    prev=[w[:324].reshape(12,27).T,w[324:336],w[336:348],w[372]]
    np.testing.assert_array_equal(T['flatten'](prev),w)
    models={}
    for mode,cap,seed in (('local',.08,2051),('axial',.08,2052),('axial',.12,2053)):
      train=[prepare(pair,e,mode) for pair in old+data[:4] for e in (.5,1.,2.,4.)]
      params=fit(train,seed,cap);del train
      name=f'{mode}_{cap:.2f}_{seed}';models[name]=(mode,cap,params)
      w=T['flatten'](params);assert w.shape==(375,) and np.isfinite(w).all()
      (a.output/(name+'.json')).write_text(json.dumps({'weights':w.tolist(),'parameters':375,'encoding':'scRGB','output':'direct_linear_gain','receptive_field':mode,'cap':cap,'sha256':hashlib.sha256(w.astype('<f4').tobytes()).hexdigest(),'runtime_approved':False},indent=2)+'\n')
    cases=metrics([(pair,e) for pair in data[4:] for e in (.5,1.,2.,4.)],models,prev)
    decisions={n:assess(cases,n) for n in ['previous','oracle_08','oracle_12',*models]}
    eligible=[n for n in models if decisions[n]['development_gate']]
    selected=max(eligible,key=lambda n:decisions[n]['mean_material_improvement']) if eligible else None
    report={'development_only':True,'selected_by_validation':selected,'decisions':decisions,'cases':cases,
      'limitations':'Known validation scenes reused for architecture development. Oracle uses unavailable target data and is not deployable. Direct gain candidate requires separate shader and unseen quality tests; no runtime promotion.'}
    (a.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
