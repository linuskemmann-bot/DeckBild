"""Portable, bounded architecture search. Original weights only.
Scene RGB-only research; clean held-out images are not proof of pre-UI routing.
Fixed training/validation split, preregistered specs, no selection on blind test.
"""
import argparse, hashlib, json, runpy, zipfile
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
R=runpy.run_path(str(HERE/'rgb-environment-student.py')); V=R['V']
P=runpy.run_path(str(HERE/'rgb-protected-student.py')); M=V['M']
SPECS={'w12_f2':(12,1,2),'w32_f4':(32,2,4),'w64_f4':(64,2,4),'w128_f4':(128,2,4)}
LIMIT=np.array([.1,.1,.1,.25],dtype='f4')
def shapes(n,depth):
    return [(27,n),(n,)]+([(n,n),(n,)] if depth==2 else [])+[(n,4),(4,)]
def count(n,depth):return sum(int(np.prod(s)) for s in shapes(n,depth))
def macs(n,depth):return 27*n+(n*n if depth==2 else 0)+4*n
def prepare(d,f):
    h,w=V['shape'](d);x=d['x']
    a=V['prepare']({**d,'mask':np.ones_like(d['mask'])},f);a['d']=d
    low=a['low'];ids,ws=M['links'](h,w,*low.shape[:2]);colors=low.reshape(-1,3)[ids]
    bil=(ws[...,None]*colors).sum(1);diff=x-bil;dist=(diff**2).sum(1)
    weights=ws*np.exp(-np.sum((x[:,None]-colors)**2,axis=-1)/.0128);total=weights.sum(1)
    guided=weights/np.maximum(total[:,None],1e-8)*np.clip(total[:,None]/.25,0,1)
    t=np.clip((dist-.0020)/.0010,0,1);t=t*t*(3-2*t)
    im=x.reshape(h,w,3);pad=np.pad(im,((1,1),(1,1),(0,0)),mode='edge')
    local=np.maximum.reduce([np.max(np.abs(pad[j:j+h,k:k+w]-im),2) for j in range(3) for k in range(3)]).ravel()
    gate=np.clip((local-.004)/.024,0,1)*np.clip((.38-local)/.18,0,1)
    a['coef']=((ws*(1-t[:,None])+guided*t[:,None])*gate[:,None]).astype('f4')
    a['high']=(np.clip(diff,-.12,.12)*np.clip(1-dist[:,None]/.06,0,1)).astype('f4')
    a['full_ids']=ids
    yy,xx=np.indices((h,w));inside=((yy>=8)&(yy<h-8)&(xx>=8)&(xx<w-8)).ravel()
    pools=[np.flatnonzero(d['mask']&(d['idx']==i)&inside) for i in range(1,9)]
    pools.append(np.flatnonzero(~d['mask']&inside))
    a['pools']=[p for p in pools if len(p)]
    return a
def init(spec,seed):
    n,depth,_=spec;r=np.random.default_rng(seed)
    p=[]
    for s in shapes(n,depth):
        p.append((r.normal(0,np.sqrt(2/s[0]),s)*.25).astype('f4') if len(s)==2 else np.zeros(s,'f4'))
    p[-2]*=.1
    return p
def infer(features,p):
    activations=[features]
    for j in range(0,len(p)-2,2):
        activations.append(np.maximum(activations[-1]@p[j]+p[j+1],0))
    return activations[-1]@p[-2]+p[-1],activations
def forward(a,p,i):
    ids=a['full_ids'][i];flat=ids.ravel()
    raw,acts=infer(a['f'][flat],p)
    r=np.clip(raw,-LIMIT,LIMIT).astype('f2').astype('f4').reshape(len(i),4,4)
    coef=a['coef'][i];high=a['high'][i];mix=(coef[...,None]*r).sum(1)
    x=a['d']['x'][i];pre=x+mix[:,:3]+mix[:,3,None]*high
    return np.clip(pre,0,1),pre,(raw,acts,coef,high)
def backward(p,err,pre,state):
    raw,acts,coef,high=state
    err=err*((pre>0)&(pre<1))
    e=np.concatenate([err,(err*high).sum(1,keepdims=True)],1)
    e=(e[:,None,:]*coef[...,None]).reshape(-1,4)*((raw>-LIMIT)&(raw<LIMIT))
    result=[None]*len(p)
    for j in range(len(p)-2,-1,-2):
        a=acts[j//2];result[j]=a.T@e;result[j+1]=e.sum(0)
        if j:e=(e@p[j].T)*(a>0)
    return result
def predict(a,p):
    x=a['d']['x'];out=np.empty_like(x)
    for start in range(0,len(x),1024):
        i=np.arange(start,min(start+1024,len(x)));out[i]=forward(a,p,i)[0]
    assert np.isfinite(out).all()
    np.testing.assert_array_equal(out[np.all(a['coef']==0,axis=1)],x[np.all(a['coef']==0,axis=1)])
    return out
def fit(items,spec,seed,steps):
    n,depth,f=spec;p=init(spec,seed);rng=np.random.default_rng(seed+100)
    mom=[np.zeros_like(v) for v in p];var=[np.zeros_like(v) for v in p]
    views=[(prepare(d,f),prepare(V['shifted'](d,1,1),f)) for d in items]
    for step in range(1,steps+1):
        a,b=views[rng.integers(len(views))]
        i=np.concatenate([rng.choice(pool,20) for pool in a['pools']]);_,w=V['shape'](a['d']);j=i+w+1
        x=a['d']['x'][i];xx=b['d']['x'][j];np.testing.assert_array_equal(x,xx)
        o,pre,s=forward(a,p,i);ob,preb,sb=forward(b,p,j)
        phase=6*((o-x)-(ob-xx))/o.size
        ga=backward(p,P['grad'](a,i,o,(8.,4.,.25))+phase,pre,s)
        gb=backward(p,P['grad'](b,j,ob,(8.,4.,.25))-phase,preb,sb)
        for v,m,q,g,h in zip(p,mom,var,ga,gb):
            delta=(g+h)*.5;m*=.9;m+=.1*delta;q*=.999;q+=.001*delta*delta
            v-=.0006*(m/(1-.9**step))/(np.sqrt(q/(1-.999**step))+1e-8)
        if step%400==0:print('architecture_step',spec,seed,step,flush=True)
    assert all(np.isfinite(v).all() for v in p)
    return p
def metrics(d,p,spec):
    a=prepare(d,spec[2]);x=d['x'];y=d['y'];out=predict(a,p)
    regions={'foreground':d['mask'],'background':~d['mask']}
    regions.update({n:d['mask']&(d['idx']==i) for i,n in enumerate(R['NAMES'],1)})
    rows={n:{'pixels':int(m.sum()),'identity_mae':float(np.abs(x[m]-y[m]).mean()),'model_mae':float(np.abs(out[m]-y[m]).mean())} for n,m in regions.items() if m.any()}
    h,w=V['shape'](d);orig=(out-x).reshape(h,w,3);ph=[]
    for dy,dx in ((0,1),(1,0),(1,1),(2,2)):
        moved=V['shifted'](d,dy,dx);corr=(predict(prepare(moved,spec[2]),p)-moved['x']).reshape(h,w,3)
        e=np.abs(corr[24+dy:h-24+dy,24+dx:w-24+dx]-orig[24:h-24,24:w-24])
        ph.append((float(e.mean()),float(np.quantile(e,.99))))
    phase={'mean':float(np.mean([v[0] for v in ph])),'worst_p99':max(v[1] for v in ph)}
    return {'regions':rows,'phase':phase,'gate':P['gate'](rows,phase),'score':P['score'](rows,phase)},out
def package(p,spec,seed):
    n,depth,f=spec;flat=np.concatenate([v.ravel() for v in p]).astype('<f4')
    assert len(flat)==count(n,depth)
    return {'schema':1,'architecture':'local dense RGB residual','width':n,'depth':depth,'factor':f,'parameters':len(flat),'mac_per_low_pixel':macs(n,depth),'weights':flat.tolist(),'sha256':hashlib.sha256(flat.tobytes()).hexdigest(),'seed':seed,'runtime_approved':False}
def unpack(pkg):
    spec=(pkg['width'],pkg['depth'],pkg['factor']);flat=np.asarray(pkg['weights'],dtype='<f4')
    ss=shapes(*spec[:2]);sizes=[int(np.prod(s)) for s in ss]
    assert sum(sizes)==len(flat)==pkg['parameters'] and np.isfinite(flat).all()
    assert hashlib.sha256(flat.tobytes()).hexdigest()==pkg['sha256'] and pkg['runtime_approved'] is False
    return [v.reshape(s) for v,s in zip(np.split(flat,np.cumsum(sizes)[:-1]),ss)],spec
def original(path):
    with zipfile.ZipFile(path) as z:
        hits=[n for n in z.namelist() if n.endswith('rgb_texture_guard.json')];assert len(hits)==1
        pkg=json.loads(z.read(hits[0]))
    assert pkg['sha256']=='639ca9b26261cfb9b8f6e24f9f4154f39490c93ef364b81ace1df2ac5088e5ca'
    p=V['unpack'](pkg);return [p[0],p[1],p[4],p[5]],(12,1,2)
def train(initial,old,failed,validation,out,steps):
    data=R['load_archive'](old)
    train=[d for d in data if d['meta']['split']=='train']+R['load_archive'](failed)
    valid=R['load_archive'](validation)
    assert len(train)>=4 and len(valid)==2
    train=[P['quantized'](d) for d in train];valid=[P['quantized'](d) for d in valid]
    hashes=[P['source_hash'](d) for d in train+valid];assert len(set(hashes))==len(hashes)
    out.mkdir(parents=True,exist_ok=False)
    report={'runtime_approved':False,'seen_hashes':hashes,'training':[d['name'] for d in train],'validation':[d['name'] for d in valid],'models':{}}
    base,spec=original(initial)
    for name in ['original388',*SPECS]:
        if name=='original388':p=base;sp=spec;seed=0
        else:sp=SPECS[name];seed=14510;p=fit(train,sp,seed,steps)
        pkg=package(p,sp,seed)
        rows=[metrics(d,p,sp)[0] for d in valid]
        report['models'][name]={'sha256':pkg['sha256'],'parameters':pkg['parameters'],'factor':sp[2],'mac_800p':macs(*sp[:2])*(1280//sp[2])*(800//sp[2]),'validation':rows,'score':max(r['score'] for r in rows),'validation_gate':all(r['gate'] for r in rows)}
        (out/(name+'.json')).write_text(json.dumps(pkg,indent=2,allow_nan=False))
        np.asarray(pkg['weights'],dtype='<f4').tofile(out/(name+'.f32'))
        print('architecture_validation',name,report['models'][name]['score'],report['models'][name]['validation_gate'],flush=True)
    # Pareto frontier, no invented conversion from MAC count to hardware ms.
    rs=report['models']
    report['pareto']=[n for n,r in rs.items() if not any(s['score']<=r['score'] and s['mac_800p']<=r['mac_800p'] and (s['score']<r['score'] or s['mac_800p']<r['mac_800p']) for k,s in rs.items() if k!=n)]
    eligible=[n for n in report['pareto'] if rs[n]['validation_gate']]
    report['preselected']=min(eligible,key=lambda n:rs[n]['score']) if eligible else None
    (out/'training-report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print('architecture_preselected='+str(report['preselected']),flush=True)
def test(frozen,scenes,out):
    r=json.loads((frozen/'training-report.json').read_text())
    ds=[V['load'](p,p.parent.name) for p in sorted(scenes.glob('*/pair.npz'))]
    hashes=[P['source_hash'](d) for d in ds];assert len(ds)==2 and len(set(hashes))==2 and not set(hashes)&set(r['seen_hashes']) and all(d['meta']['split']=='test' for d in ds)
    models={}
    for n,v in r['models'].items():
        pkg=json.loads((frozen/(n+'.json')).read_text());assert pkg['sha256']==v['sha256'];models[n]=unpack(pkg)
    out.mkdir(parents=True,exist_ok=False)
    result={'runtime_approved':False,'preselected':r['preselected'],'validation_pareto':r['pareto'],'cases':{},'gates':{}}
    for d in ds:
        d=P['quantized'](d);h,w=V['shape'](d);rows={};imgs=[d['x']]
        for n,(p,sp) in models.items():
            rows[n],img=metrics(d,p,sp);imgs.append(img)
        imgs.append(d['y']);result['cases'][d['name']]=rows
        Image.fromarray(np.uint8(np.clip(np.concatenate([v.reshape(h,w,3) for v in imgs],1),0,1)*255+.5)).save(out/(d['name']+'.png'))
    result['gates']={n:all(v[n]['gate'] for v in result['cases'].values()) for n in models}
    result['preselected_gate']=bool(r['preselected'] and result['gates'][r['preselected']])
    result['columns']=['source',*models,'target']
    (out/'holdout-report.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    print('architecture_holdout_json='+json.dumps(result,allow_nan=False),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser();sub=a.add_subparsers(dest='mode',required=True)
    t=sub.add_parser('train')
    for n in ('initial','old','failed','validation','out'):t.add_argument(n,type=Path)
    t.add_argument('--steps',type=int,default=1200)
    t=sub.add_parser('test')
    for n in ('frozen','scenes','out'):t.add_argument(n,type=Path)
    x=a.parse_args()
    if x.mode=='train':train(x.initial,x.old,x.failed,x.validation,x.out,x.steps)
    else:test(x.frozen,x.scenes,x.out)
