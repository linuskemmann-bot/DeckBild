"""Fit the actual presentation output, not unrestricted RGB scene residuals.
Fixed 375-slot runtime layout, scalar shared luminance output. Training masks
balance examples only; inference uses only RGB. Previously seen eval assets.
"""
import argparse,json,runpy,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
LUMA=np.array([.2126,.7152,.0722],dtype='f4')
CAP=.04
def clip(x):return np.clip(x,0,1)
def prepare(d):
    h,w=d['meta']['source']['height'],d['meta']['source']['width']
    x=d['x'].reshape(h,w,3); assert h%4==0 and w%4==0
    low=x.reshape(h//4,4,w//4,4,3).mean((1,3)).astype('f2').astype('f4')
    lh,lw=low.shape[:2];pad=np.pad(low,((1,1),(1,1),(0,0)),mode='edge')
    patches=np.concatenate([pad[j:j+lh,i:i+lw] for j in range(3) for i in range(3)],-1).reshape(-1,27)-.5
    p=np.pad(x,((1,1),(1,1),(0,0)),mode='edge')
    edge=np.maximum.reduce([np.max(np.abs(p[j:j+h,i:i+w]-x),-1) for j in range(3) for i in range(3)])
    y=x@LUMA;gate=clip((.18-edge)/.12)*clip((y-.015)/.06)*clip((.98-y)/.08)
    yy,xx=np.indices((h,w),dtype='f4')
    u=(xx+.5)*lw/w-.5;v=(yy+.5)*lh/h-.5
    ix=np.floor(u).astype(int);iy=np.floor(v).astype(int);fx=u-ix;fy=v-iy
    ids=[];ws=[]
    for j in range(2):
      for i in range(2):
        qx=np.clip(ix+i,0,lw-1);qy=np.clip(iy+j,0,lh-1)
        k=(fx if i else 1-fx)*(fy if j else 1-fy)
        ids.append((qy*lw+qx).ravel())
        ws.append((k*np.exp(-np.sum((x-low[qy,qx])**2,-1)/.0128)).ravel())
    ids=np.stack(ids,1);ws=np.stack(ws,1).astype('f4');total=ws.sum(1)
    ws/=np.maximum(total[:,None],1e-8)
    return dict(d=d,patches=patches,ids=ids,ws=ws,gate=gate.ravel()*clip(total/.25),
                denom=np.maximum(y.ravel(),.015),headroom=1/np.maximum(d['x'].max(1),.0001)-1)
def predict(a,params,indices,grad=False,cap=CAP):
    W,b,V,c=params
    f=a['patches'][a['ids'][indices]]
    hidden=np.maximum(f@W+b,0)
    z=hidden@V+c
    raw=np.clip(z,-.15,.15)
    # Quantize to actual FP16 residual; straight-through estimator during fit.
    raw=raw.astype('f2').astype('f4')
    g=(raw*a['ws'][indices]).sum(1)/a['denom'][indices]
    bounded=np.clip(g,-cap,cap)*a['gate'][indices]
    gain=np.minimum(bounded,a['headroom'][indices])
    x=a['d']['x'][indices];out=x*(1+gain[:,None])
    if not grad:return out
    target=a['d']['y'][indices]
    # Background and near-identity samples resist unwanted correction.
    penalty=np.where(a['d']['mask'][indices],.15,4.).astype('f4')
    error=out-target+penalty[:,None]*(out-x)
    dg=2*np.mean(error*x,axis=1)/len(indices)
    dg*=((bounded<a['headroom'][indices])&(np.abs(g)<cap))*a['gate'][indices]/a['denom'][indices]
    dz=dg[:,None]*a['ws'][indices]*(np.abs(z)<.15)
    dh=dz[...,None]*V*(hidden>0)
    return [f.reshape(-1,27).T@dh.reshape(-1,12),dh.sum((0,1)),(hidden*dz[...,None]).sum((0,1)),np.asarray(dz.sum(),dtype='f4')]
def fit(train,seed,steps,cap=CAP):
    rng=np.random.default_rng(seed)
    params=[rng.normal(0,.06,(27,12)).astype('f4'),np.zeros(12,'f4'),rng.normal(0,.005,12).astype('f4'),np.zeros((),'f4')]
    m=[np.zeros_like(p) for p in params];v=[np.zeros_like(p) for p in params]
    for t in range(1,steps+1):
      a=train[rng.integers(len(train))];pools=a['d']['pools']
      indices=np.concatenate([rng.choice(p,max(1,256//len(p))) for p in pools])
      for p,mm,vv,g in zip(params,m,v,predict(a,params,indices,True,cap=cap)):
        mm*=.9;mm+=.1*g;vv*=.999;vv+=.001*g*g
        p-=.0003*(mm/(1-.9**t))/(np.sqrt(vv/(1-.999**t))+1e-8)
    return params
def flatten(params):
    W,b,V,c=params
    return np.concatenate([W.T.ravel(),b,np.tile(V,3),np.repeat(c,3)]).astype('f4')
def evaluate(items,models):
    sums={}
    for a in items:
      d=a['d'];m=d['mask'];idx=d['idx'];x=d['x'];y=d['y'];indices=np.arange(len(x))
      regions={'head':m} if d['family']=='head' else {k:m&(idx==j) for j,k in enumerate(['skin_proxy','fabric','leather','metal','floor'],1)}
      regions['background']=~m
      out={'identity':x}
      for name,params in models.items():
        out[name]=np.concatenate([predict(a,params,i) for i in np.array_split(indices,max(1,len(indices)//4096))])
      for k,r in regions.items():
        if not r.any():continue
        s=sums.setdefault(k,{'n':0,'mae':{n:0. for n in out},'changed':{n:0. for n in out}})
        s['n']+=int(r.sum())
        for n,o in out.items():
          s['mae'][n]+=float(np.abs(o[r]-y[r]).sum()/3)
          s['changed'][n]+=float(np.abs(o[r]-x[r]).sum()/3)
    for s in sums.values():
      for k in ('mae','changed'):
        for n in s[k]:s[k][n]/=s['n']
    return sums
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('materials','heads','pbr','independent','output'):p.add_argument(n,type=Path)
    a=p.parse_args();a.output.mkdir(exist_ok=True,parents=True)
    load=runpy.run_path(str(HERE/'mixed-appearance-study.py'))['load']
    def read(path,names,fam):
      with zipfile.ZipFile(path) as z:return [prepare(load(z,n,fam)) for n in names]
    train=read(a.materials,['material-11','material-22'],'material')+read(a.heads,[f'view-{i}' for i in range(3)],'head')
    val=read(a.materials,['material-33'],'material')+read(a.heads,['view-3'],'head')
    test=read(a.pbr,['pbr-66','pbr-77'],'material')+read(a.independent,[f'renders/view-{i}' for i in range(4)],'head')
    assert all(t['d']['meta']['split']=='train' for t in train)
    assert all(t['d']['meta']['split']=='test' for t in test)
    models={f'seed_{seed}':fit(train,seed,5000) for seed in (2027,2028,2029)}
    validation=evaluate(val,models)
    # Select only from development validation, never from test materials.
    selected=min(models,key=lambda n:np.mean([s['mae'][n]/max(s['mae']['identity'],1e-8) for s in validation.values()]))
    results=evaluate(test,models)
    critical=['metal','head'];others=['skin_proxy','fabric','leather','floor']
    decisions={}
    for name in models:
      improvement=float(np.mean([1-results[r]['mae'][name]/max(results[r]['mae']['identity'],1e-8) for r in others]))
      decisions[name]={'mean_material_improvement':improvement,'critical_no_regression':all(results[r]['mae'][name]<=results[r]['mae']['identity']+.001 for r in critical),'background_mean_change':results['background']['changed'][name]}
      q=decisions[name];q['development_gate']=bool(improvement>=.05 and q['critical_no_regression'] and q['background_mean_change']<=.003)
    w=flatten(models[selected]);assert w.shape==(375,) and np.isfinite(w).all()
    # Cross-check exported weights with existing RGB presentation simulator.
    render=runpy.run_path(str(HERE/'presentation-quality-study.py'))['render']
    for i,item in enumerate(test):
      d=item['d'];h,ww=d['meta']['source']['height'],d['meta']['source']['width']
      x=d['x'].reshape(h,ww,3)
      actual=render(x,w)['current_4pct']
      expected=np.concatenate([predict(item,models[selected],ix) for ix in np.array_split(np.arange(h*ww),max(1,h*ww//4096))]).reshape(h,ww,3)
      np.testing.assert_allclose(actual,expected,atol=.00025,rtol=0)
      Image.fromarray(np.uint8(clip(np.concatenate([x,actual,d['y'].reshape(h,ww,3)],1))*255+.5)).save(a.output/f'comparison-{i}.png')
    (a.output/'candidate.json').write_text(json.dumps({'parameters':375,'weights':w.tolist(),'development_only':True,'selected':selected,'runtime_approved':False},indent=2)+'\n')
    report={'development_only':True,'selected_by_validation':selected,'validation':validation,'test':results,'decisions':decisions,
      'limitations':'Existing inspected assets, no independent blind evidence, SDR only, no game or temporal integration; no automatic runtime promotion.'}
    (a.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
