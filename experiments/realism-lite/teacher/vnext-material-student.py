"""Independent Realism vNext: material-aware supervision, spatial context and
bounded detail modulation. RGB-only at inference; geometry/labels are fixture
supervision, not inferred game material IDs. No vendor weights or game install.
"""
import argparse,hashlib,io,json,runpy,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
M=runpy.run_path(str(HERE/'multiscale-context-student.py'))
NAMES=('skin_proxy','fabric','leather','metal','floor')
SPECS={'quarter_rgb_control':(4,12,0,False),'half_rgb':(2,12,0,False),
       'half_detail':(2,12,0,True),'half_context_detail':(2,12,8,True)}
def load(path,name):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:z.write(path,'pair/pair.npz')
    with zipfile.ZipFile(b) as z:return M['LOAD'](z,'pair','material')|{'name':name}
def old_data(archive):
    ds=[]
    with zipfile.ZipFile(archive) as z:
        for seed in (1103,1229,1357,1481):
            suffix=f'robust-holdout-{seed}/pair.npz'
            found=[n for n in z.namelist() if n==suffix or n.endswith('/'+suffix)]
            if len(found)!=1:raise ValueError('missing known fixture')
            ds.append(M['LOAD'](z,found[0].rsplit('/',1)[0],'material'))
    return ds
def shape(d):return d['meta']['source']['height'],d['meta']['source']['width']
def shifted(d,dy,dx):
    h,w=shape(d)
    def shift(v):return np.roll(v.reshape(h,w,*v.shape[1:]),(dy,dx),(0,1)).reshape(v.shape)
    return {**d,**{k:shift(d[k]) for k in ('x','y','mask','idx')}}
def prepare(d,factor):
    # Reuse the same pixel-centre convention, FP16 storage and guided
    # reconstruction as existing independent shaders, at the selected scale.
    M['prepare'].__globals__['FACTOR']=factor
    a=M['prepare'](d);h,w=shape(d)
    ids,ws=M['links'](h,w,*a['low'].shape[:2]);x=d['x']
    colors=a['low'].reshape(-1,3)[ids];bil=(ws[...,None]*colors).sum(1)
    weights=ws*np.exp(-np.sum((x[:,None]-colors)**2,axis=-1)/.0128)
    total=weights.sum(1)
    mask=d['mask'].reshape(h,w);pad=np.pad(mask,1,mode='edge')
    count=sum(pad[j:j+h,i:i+w].astype('f4') for j in range(3) for i in range(3)).ravel()
    gate=d['mask']*np.clip((count-4)/5,0,1)
    fast=(count==9)&(np.sum((x-bil)**2,axis=-1)<=.0025)
    coef=np.where(fast[:,None],ws,weights/np.maximum(total[:,None],1e-8)*np.clip(total[:,None]/.25,0,1))*gate[:,None]
    # Detail modulation uses ONLY already existing local source texture.
    # Limit gain to modest ±25% and damp on large color discontinuities.
    high=np.clip(x-bil,-.12,.12)
    high*=np.clip(1.-np.sum((x-bil)**2,axis=-1,keepdims=True)/.06,0,1)
    # Training/holdout geometry masks are privileged. Never claim these
    # masks are known from RGB in a game; runtime integration remains gated.
    yy,xx=np.indices((h,w));interior=(yy>=8)&(yy<h-8)&(xx>=8)&(xx<w-8)
    pools=[np.flatnonzero(d['mask']&(d['idx']==i)&interior.ravel()) for i in range(1,6)]
    pools.append(np.flatnonzero(~d['mask']&interior.ravel()))
    a.update(full_ids=ids,coef=coef.astype('f4'),high=high.astype('f4'),full_pools=[p for p in pools if len(p)])
    return a
def init(spec,seed):
    factor,width,context,detail=spec
    p=M['init'](width,context,seed)
    if detail:
        p[-2]=np.pad(p[-2],((0,0),(0,1)))
        p[-1]=np.pad(p[-1],(0,1))
    return p
def forward(a,p,i=None):
    if i is None:i=np.arange(len(a['d']['x']))
    ids=a['full_ids'][i];coef=a['coef'][i];flat=ids.ravel()
    raw,h,g,z=M['forward'](a,p,flat)
    lim=np.array([.10,.10,.10]+([.25] if raw.shape[1]==4 else []),'f4')
    r=np.clip(raw,-lim,lim).astype('f2').astype('f4').reshape(len(i),4,-1)
    mix=(coef[...,None]*r).sum(1)
    delta=mix[:,:3].copy()
    if raw.shape[1]==4:delta+=mix[:,3,None]*a['high'][i]
    x=a['d']['x'][i];pre=x+delta;out=np.clip(pre,0,1)
    return out,pre,(raw,h,g,z,flat,coef,lim)
def back(a,p,i,err,state,pre):
    raw,h,g,z,flat,coef,lim=state
    err=err*((pre>0)&(pre<1))
    e=err if raw.shape[1]==3 else np.concatenate([err,(err*a['high'][i]).sum(1,keepdims=True)],1)
    e=(e[:,None,:]*coef[...,None]).reshape(-1,raw.shape[1])*((raw>-lim)&(raw<lim))
    W,b,U,c,V,bias=p;width=W.shape[1];context=U.shape[1]
    dz=e@V.T;dh=dz[:,:width]*(h>0)
    if context:
        dg=dz[:,None,width:]*a['ws'][flat,:,None]*(g>0)
        gu=a['coarse'][a['ids'][flat]].reshape(-1,27).T@dg.reshape(-1,context);gc=dg.sum((0,1))
    else:gu=np.zeros_like(U);gc=np.zeros_like(c)
    return [a['f'][flat].T@dh,dh.sum(0),gu,gc,z.T@e,e.sum(0)]
def supervised(a,i,out):
    d=a['d'];x=d['x'][i];y=d['y'][i];err=out-y;ref=np.abs(x-y)
    region=np.where(np.isin(d['idx'][i],[4,5]),3.,1.).astype('f4')[:,None]
    excess=np.maximum(np.abs(err)-ref-.0005,0)
    protect=np.where(ref<.006,2.5,0.).astype('f4')
    return (2*(err+5*region*excess*np.sign(err)+protect*(out-x))/err.size).astype('f4')
def fit(items,spec,seed,steps):
    p=init(spec,seed);r=np.random.default_rng(seed+100)
    mom=[np.zeros_like(v) for v in p];var=[np.zeros_like(v) for v in p]
    factor=spec[0];phases=((0,1),(1,0),(1,1),(2,1),(1,3),(3,3))
    # Precompute aligned translated views. Only training data enters here.
    training=[(prepare(d,factor),[(dy,dx,prepare(shifted(d,dy,dx),factor)) for dy,dx in phases]) for d in items]
    for step in range(1,steps+1):
        a,views=training[r.integers(len(training))]
        dy,dx,b=views[r.integers(len(views))]
        pools=a['full_pools'];i=np.concatenate([r.choice(pool,32) for pool in pools])
        _,w=shape(a['d']);j=i+dy*w+dx
        x=a['d']['x'][i];xx=b['d']['x'][j];np.testing.assert_array_equal(x,xx)
        out,pre,state=forward(a,p,i);outb,preb,stateb=forward(b,p,j)
        # Pairwise consistency on the *correction*, not the changing scene.
        # This is translation robustness, not motion-vector reprojection.
        phase=(out-x)-(outb-xx);pg=(4*phase/phase.size).astype('f4')
        ga=back(a,p,i,supervised(a,i,out)+pg,state,pre)
        gb=back(b,p,j,supervised(b,j,outb)-pg,stateb,preb)
        for v,m,q,g,h in zip(p,mom,var,ga,gb):
            grad=(g+h)*.5
            m*=.9;m+=.1*grad;q*=.999;q+=.001*grad*grad
            v-=.001*(m/(1-.9**step))/(np.sqrt(q/(1-.999**step))+1e-8)
    return p
def predict(a,p):
    # Chunked CPU path avoids large intermediate full-resolution feature arrays.
    x=a['d']['x'];result=np.empty_like(x)
    for start in range(0,len(x),8192):
        i=np.arange(start,min(len(x),start+8192));result[i]=forward(a,p,i)[0]
    assert np.isfinite(result).all()
    np.testing.assert_array_equal(result[~a['d']['mask']],x[~a['d']['mask']])
    return result
def metrics(a,p):
    d=a['d'];x=d['x'];y=d['y'];out=predict(a,p);mask=d['mask'];idx=d['idx']
    regions={name:mask&(idx==i) for i,name in enumerate(NAMES,1)}
    regions.update(foreground=mask,background=~mask)
    rows={}
    h,w=shape(d)
    # Same-material neighboring pairs: compare texture/edge contrast errors
    # without scoring changed silhouettes as material detail.
    xyz=[v.reshape(h,w,3) for v in (x,y,out)]
    for name,r in regions.items():
        if not r.any():continue
        row={'pixels':int(r.sum()),'identity_mae':float(np.abs(x[r]-y[r]).mean()),
             'model_mae':float(np.abs(out[r]-y[r]).mean()),
             'p99_change':float(np.quantile(np.abs(out[r]-x[r]),.99))}
        rr=r.reshape(h,w);edge=rr[:,1:]&rr[:,:-1]
        if edge.any():
            dx,dy,dp=[v[:,1:]-v[:,:-1] for v in xyz]
            row.update(identity_detail_mae=float(np.abs(dx[edge]-dy[edge]).mean()),model_detail_mae=float(np.abs(dp[edge]-dy[edge]).mean()))
        rows[name]=row
    return rows,out
def phase(d,p,factor):
    h,w=shape(d);orig=(predict(prepare(d,factor),p)-d['x']).reshape(h,w,3)
    means=[];tails=[]
    for dy,dx in ((0,1),(1,0),(1,1),(2,2),(3,3),(4,4)):
        moved=shifted(d,dy,dx);pred=(predict(prepare(moved,factor),p)-moved['x']).reshape(h,w,3)
        e=np.abs(pred[24+dy:h-24+dy,24+dx:w-24+dx]-orig[24:h-24,24:w-24])
        means.append(float(e.mean()));tails.append(float(np.quantile(e,.99)))
    return {'mean':float(np.mean(means)),'worst_p99':max(tails),'cases':len(means)}
def score(rows,ph):
    # Equal weight material regions, plus explicit tail/phase regression cost.
    ratios=[rows[k]['model_mae']/max(rows[k]['identity_mae'],1e-6) for k in NAMES if k in rows]
    reg=sum(max(0,rows[k]['model_mae']-rows[k]['identity_mae']-.001) for k in ('metal','floor') if k in rows)
    return float(np.mean(ratios)+25*reg+10*ph['mean']+2*ph['worst_p99'])
def package(p,spec,seed):
    flat=np.concatenate([v.ravel() for v in p]).astype('<f4')
    f,w,c,detail=spec;o=4 if detail else 3
    return {'schema':1,'architecture':'local/coarse RGB residual and bounded existing-detail gain','factor':f,'local_width':w,'coarse_width':c,'outputs':o,
            'parameters':len(flat),'nominal_mac_per_low_pixel':27*w+27*c/4+(w+c)*o,
            'weights':flat.tolist(),'sha256':hashlib.sha256(flat.tobytes()).hexdigest(),'seed':seed,'runtime_approved':False}
def unpack(pkg):
    w,c,o=pkg['local_width'],pkg['coarse_width'],pkg['outputs']
    shapes=[(27,w),(w,),(27,c),(c,),(w+c,o),(o,)]
    flat=np.asarray(pkg['weights'],dtype='<f4');sizes=[int(np.prod(s)) for s in shapes]
    assert pkg['runtime_approved'] is False and sum(sizes)==len(flat) and hashlib.sha256(flat.tobytes()).hexdigest()==pkg['sha256']
    return [v.reshape(s) for v,s in zip(np.split(flat,np.cumsum(sizes)[:-1]),shapes)]
def read_scenes(root,split):
    ds=[load(p,p.parent.name) for p in sorted(root.glob('*/pair.npz'))]
    if not ds or any(d['meta']['split']!=split for d in ds):raise ValueError('wrong split')
    return ds
def train(archive,root,out,steps):
    old=old_data(archive);fresh=read_scenes(root/'train','train');valid=read_scenes(root/'validation','validation')
    items=old[:2]+fresh
    validation=[old[2]]+valid
    hashes=[d['meta']['source']['scene_sha256'] for d in items+validation]
    assert len(set(hashes))==len(hashes)
    out.mkdir(exist_ok=False,parents=True)
    report={'training_scenes':[d['name'] for d in items],'validation_scenes':[d['name'] for d in validation],'scene_sha256':hashes,
            'steps':steps,'variants':{},'runtime_approved':False}
    for name,spec in SPECS.items():
        trials=[]
        for seed in (3411,3412):
            p=fit(items,spec,seed,steps)
            rows=[]
            for d in validation:
                r,_=metrics(prepare(d,spec[0]),p);ph=phase(d,p,spec[0]);rows.append({'scene':d['name'],'regions':r,'phase':ph,'score':score(r,ph)})
            trials.append((float(np.mean([r['score'] for r in rows])),seed,p,rows))
        loss,seed,p,rows=min(trials,key=lambda t:t[0]);pkg=package(p,spec,seed)
        (out/(name+'.json')).write_text(json.dumps(pkg,indent=2,allow_nan=False))
        report['variants'][name]={'score':loss,'seed':seed,'validation':rows,'sha256':pkg['sha256'],'parameters':pkg['parameters'],'nominal_mac_per_low_pixel':pkg['nominal_mac_per_low_pixel']}
        print('vnext_validation',name,loss,flush=True)
    report['selected_by_validation']=min(report['variants'],key=lambda n:report['variants'][n]['score'])
    (out/'training-report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
def holdout(frozen,root,out):
    report=json.loads((frozen/'training-report.json').read_text());ds=read_scenes(root,'test')
    assert all(d['meta']['source']['scene_sha256'] not in report['scene_sha256'] for d in ds)
    assert len(set(d['meta']['source']['scene_sha256'] for d in ds))==len(ds)
    models={}
    for n,r in report['variants'].items():
        pkg=json.loads((frozen/(n+'.json')).read_text());assert pkg['sha256']==r['sha256']
        models[n]=(pkg,unpack(pkg))
    out.mkdir(exist_ok=False,parents=True)
    result={'selected_by_validation':report['selected_by_validation'],'runtime_approved':False,'scenes':{},'gates':{},
            'limitations':'Synthetic procedural physically rendered scenes; no device timing, game material inference, actual HUD mask or temporal reprojection.'}
    for d in ds:
        rows={};imgs=[d['x']];h,w=shape(d)
        for n,(pkg,p) in models.items():
            r,img=metrics(prepare(d,pkg['factor']),p);ph=phase(d,p,pkg['factor'])
            rows[n]={'regions':r,'phase':ph};imgs.append(img)
        imgs.append(d['y'])
        Image.fromarray(np.uint8(np.clip(np.concatenate([v.reshape(h,w,3) for v in imgs],1),0,1)*255+.5)).save(out/(d['name']+'.png'))
        result['scenes'][d['name']]=rows
    for n in models:
        rs=[x[n] for x in result['scenes'].values()]
        result['gates'][n]=all(r['regions']['foreground']['model_mae']<r['regions']['foreground']['identity_mae'] and all(r['regions'][k]['model_mae']<=r['regions'][k]['identity_mae']+.001 for k in ('metal','floor')) and r['phase']['mean']<=.003 and r['phase']['worst_p99']<=.025 and r['regions']['foreground'].get('model_detail_mae',0)<=r['regions']['foreground'].get('identity_detail_mae',0)+.001 for r in rs)
    result['columns']=['source',*models,'target']
    (out/'holdout-report.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    print('vnext_holdout_json='+json.dumps(result,allow_nan=False),flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='mode',required=True)
    t=sub.add_parser('train');t.add_argument('archive',type=Path);t.add_argument('scenes',type=Path);t.add_argument('output',type=Path);t.add_argument('--steps',type=int,default=3000)
    h=sub.add_parser('holdout');h.add_argument('frozen',type=Path);h.add_argument('scenes',type=Path);h.add_argument('output',type=Path)
    a=p.parse_args()
    if a.mode=='train':train(a.archive,a.scenes,a.output,a.steps)
    else:holdout(a.frozen,a.scenes,a.output)
if __name__=='__main__':main()
