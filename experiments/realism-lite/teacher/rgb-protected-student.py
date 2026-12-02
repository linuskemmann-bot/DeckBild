"""RGB protection fine-tuning, original DeckBild 388-weight model only.
Earlier failed holdouts are development data. Separate new layouts are blind.
Training labels are privileged; inference uses RGB exclusively. No runtime approval.
"""
import argparse,json,hashlib,runpy,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
R=runpy.run_path(str(HERE/'rgb-environment-student.py'));V=R['V']
O=runpy.run_path(str(HERE/'nr-residual-student.py'))
SPECS={'metal_guard':(8.,4.,.25),'strong_guard':(16.,8.,.5),'preserve_guard':(24.,12.,1.)}
def source_hash(d):return d['meta']['source']['scene_sha256']
def quantized(d):
    return {**d,'x':(np.uint8(np.clip(d['x'],0,1)*255+.5).astype('f4')/255)}
def prepare(d):
    a=R['prepare'](d,True);h,w=V['shape'](d);x=d['x'];low=a['low']
    ids,ws=V['M']['links'](h,w,*low.shape[:2]);colors=low.reshape(-1,3)[ids]
    bil=(ws[...,None]*colors).sum(1);dist=((x-bil)**2).sum(1)
    weights=ws*np.exp(-np.sum((x[:,None]-colors)**2,axis=-1)/.0128);total=weights.sum(1)
    guided=weights/np.maximum(total[:,None],1e-8)*np.clip(total[:,None]/.25,0,1)
    t=np.clip((dist-.0020)/.0010,0,1);t=t*t*(3-2*t)
    im=x.reshape(h,w,3);pad=np.pad(im,((1,1),(1,1),(0,0)),mode='edge')
    local=np.maximum.reduce([np.max(np.abs(pad[j:j+h,k:k+w]-im),2) for j in range(3) for k in range(3)]).ravel()
    gate=np.clip((local-.004)/.024,0,1)*np.clip((.38-local)/.18,0,1)
    a['coef']=((ws*(1-t[:,None])+guided*t[:,None])*gate[:,None]).astype('f4')
    # Pool boundaries need space for translated pairs.
    yy,xx=np.indices((h,w));inside=((yy>=8)&(yy<h-8)&(xx>=8)&(xx<w-8)).ravel()
    a['metal_pool']=np.flatnonzero(d['mask']&(d['idx']==4)&inside)
    a['protect_pool']=np.flatnonzero((~d['mask']|np.isin(d['idx'],[4,5,7,8]))&inside)
    return a
def grad(a,i,out,spec):
    metal,protect,preserve=spec;d=a['d'];x=d['x'][i];y=d['y'][i];err=out-y
    ref=np.abs(x-y);idx=d['idx'][i];bg=~d['mask'][i]
    critical=bg|np.isin(idx,[4,5,7,8]);m=(idx==4)&~bg
    importance=np.where(m,metal,np.where(critical,protect,1.)).astype('f4')[:,None]
    excess=np.maximum(np.abs(err)-ref-.00025,0)
    # Strong asymmetric loss on actual protected-region regressions, not a
    # claim that these labels can be recognized by the game-time model.
    reg=np.where(critical[:,None],importance*12.,3.)
    identity=np.where(critical[:,None],preserve*importance,0.)+np.where(ref<.006,2.5,0.)
    return (2*(importance*err+reg*excess*np.sign(err)+identity*(out-x))/err.size).astype('f4')
def train_one(items,initial,spec,steps,seed):
    p=[v.copy() for v in initial];rng=np.random.default_rng(seed)
    mom=[np.zeros_like(v) for v in p];var=[np.zeros_like(v) for v in p]
    views=[(prepare(d),[(dy,dx,prepare(V['shifted'](d,dy,dx))) for dy,dx in ((0,1),(1,0),(1,1))]) for d in items]
    for step in range(1,steps+1):
        a,bv=views[rng.integers(len(views))];dy,dx,b=bv[rng.integers(len(bv))]
        pools=a['full_pools'];sample=[rng.choice(pool,24) for pool in pools]
        for name,n in (('metal_pool',96),('protect_pool',64)):
            if len(a[name]):sample.append(rng.choice(a[name],n))
        i=np.concatenate(sample);_,w=V['shape'](a['d']);j=i+dy*w+dx
        x=a['d']['x'][i];xx=b['d']['x'][j];np.testing.assert_array_equal(x,xx)
        o,pre,s=V['forward'](a,p,i);ob,preb,sb=V['forward'](b,p,j)
        phase=6*((o-x)-(ob-xx))/o.size
        ga=V['back'](a,p,i,grad(a,i,o,spec)+phase,s,pre)
        gb=V['back'](b,p,j,grad(b,j,ob,spec)-phase,sb,preb)
        for v,m,q,g,h in zip(p,mom,var,ga,gb):
            delta=(g+h)*.5;m*=.9;m+=.1*delta;q*=.999;q+=.001*delta*delta
            v-=.00035*(m/(1-.9**step))/(np.sqrt(q/(1-.999**step))+1e-8)
        if step%500==0:print('protected_training_step',seed,step,flush=True)
    assert all(np.isfinite(v).all() for v in p)
    return p
def metrics(d,p):
    a=prepare(d);x=d['x'];y=d['y'];out=R['predict'](a,p)
    regions={'foreground':d['mask'],'background':~d['mask']}
    regions.update({n:d['mask']&(d['idx']==i) for i,n in enumerate(R['NAMES'],1)})
    rows={n:{'pixels':int(m.sum()),'identity_mae':float(np.abs(x[m]-y[m]).mean()),'model_mae':float(np.abs(out[m]-y[m]).mean())} for n,m in regions.items() if m.any()}
    if 'ui' in d:
        m=d['ui'];rows['overlay']={'pixels':int(m.sum()),'identity_mae':float(np.abs(x[m]-y[m]).mean()),'model_mae':float(np.abs(out[m]-y[m]).mean())}
    return rows,out
def phase(d,p,out):
    h,w=V['shape'](d);corr=(out-d['x']).reshape(h,w,3);values=[]
    for dy,dx in ((0,1),(1,0),(1,1),(2,2)):
        moved=V['shifted'](d,dy,dx);v=(R['predict'](prepare(moved),p)-moved['x']).reshape(h,w,3)
        err=np.abs(v[24+dy:h-24+dy,24+dx:w-24+dx]-corr[24:h-24,24:w-24])
        values.append((float(err.mean()),float(np.quantile(err,.99))))
    return {'mean':float(np.mean([x[0] for x in values])),'worst_p99':max(x[1] for x in values)}
def gate(rows,ph):
    fg=rows['foreground']
    return bool(fg['model_mae']<=.95*fg['identity_mae'] and all(rows[k]['model_mae']<=rows[k]['identity_mae']+.001 for k in ('background','metal','stone','foliage','water_proxy','skin_proxy','overlay') if k in rows) and ph['mean']<=.003 and ph['worst_p99']<=.025)
def score(rows,ph):
    fg=rows['foreground'];protected=[k for k in ('background','metal','stone','foliage','water_proxy','skin_proxy','overlay') if k in rows]
    return fg['model_mae']/max(fg['identity_mae'],1e-6)+200*sum(max(0,rows[k]['model_mae']-rows[k]['identity_mae']-.001) for k in protected)+5*ph['worst_p99']
def model(path):
    with zipfile.ZipFile(path) as z:
        hits=[n for n in z.namelist() if n.endswith('rgb_texture_guard.json')]
        assert len(hits)==1;pkg=json.loads(z.read(hits[0]))
    assert pkg['sha256']=='639ca9b26261cfb9b8f6e24f9f4154f39490c93ef364b81ace1df2ac5088e5ca'
    return pkg,V['unpack'](pkg)
def train(initial,old,failed,environment,out,steps):
    pkg,p=model(initial);all_old=R['load_archive'](old)
    # Use distinct old scenes, actual previously failed scenes, and both
    # previously seen environmental holdouts; none are independent tests.
    old_train=[d for d in all_old if d['meta']['split']=='train']
    assert len(old_train)>=2
    old_train=sorted(old_train,key=lambda d:int(np.count_nonzero(d['idx']==4)),reverse=True)[:3]
    failed_data=R['load_archive'](failed);env=R['load_archive'](environment)
    assert len(failed_data)==2 and len(env)>=2
    items=[quantized(d) for d in old_train+failed_data+env[:2]]
    hashes=[source_hash(d) for d in items];assert len(hashes)==len(set(hashes))
    # Overlay examples are development views of existing scenes.
    overlay=quantized(O['overlay'](failed_data[0],12510))
    items.append(overlay)
    out.mkdir(parents=True,exist_ok=False)
    report={'runtime_approved':False,'original_sha256':pkg['sha256'],'development_hashes':hashes,'development_scenes':[d['name'] for d in items],'models':{}}
    for i,(name,spec) in enumerate(SPECS.items()):
        weights=train_one(items,p,spec,steps,12601+i)
        pack=V['package'](weights,(2,12,0,True),12601+i)
        pack.update(rgb_only=True,texture_guard=True,soft_reconstruction=True,protection_spec=list(spec))
        rows=[]
        for d in items[:-1]:
            m,img=metrics(d,weights);ph=phase(d,weights,img);rows.append({'name':d['name'],'regions':m,'phase':ph,'score':score(m,ph)})
        report['models'][name]={'sha256':pack['sha256'],'development':rows,'score':max(r['score'] for r in rows)}
        (out/(name+'.json')).write_text(json.dumps(pack,indent=2,allow_nan=False))
    report['selected_by_development']=min(report['models'],key=lambda n:report['models'][n]['score'])
    (out/'training-report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print('protected_selection='+report['selected_by_development'],flush=True)
def test(initial,frozen,scenes,out):
    report=json.loads((frozen/'training-report.json').read_text());pkg,p=model(initial)
    ds=[V['load'](q,q.parent.name) for q in sorted(scenes.glob('*/pair.npz'))]
    assert len(ds)==2 and all(d['meta']['split']=='test' for d in ds)
    hashes=[source_hash(d) for d in ds];assert len(set(hashes))==2 and not set(hashes)&set(report['development_hashes'])
    weights={'frozen_original':p}
    for name,row in report['models'].items():
        pack=json.loads((frozen/(name+'.json')).read_text());assert pack['sha256']==row['sha256'];weights[name]=V['unpack'](pack)
    out.mkdir(parents=True,exist_ok=False);result={'runtime_approved':False,'preselected':report['selected_by_development'],'holdout_hashes':hashes,'cases':{},'gates':{}}
    for i,d in enumerate(ds):
        for label,dd in [('clean',d),('overlay',O['overlay'](d,12700+i))]:
            dd=quantized(dd);h,w=V['shape'](dd);rows={};imgs=[dd['x']]
            for name,p in weights.items():
                m,img=metrics(dd,p);ph=phase(dd,p,img);rows[name]={'regions':m,'phase':ph,'gate':gate(m,ph)};imgs.append(img)
            imgs.append(dd['y']);case=d['name']+'-'+label;result['cases'][case]=rows
            Image.fromarray(np.uint8(np.clip(np.concatenate([v.reshape(h,w,3) for v in imgs],1),0,1)*255+.5)).save(out/(case+'.png'))
    for name in weights:result['gates'][name]=all(r[name]['gate'] for r in result['cases'].values())
    result['preselected_gate']=result['gates'][result['preselected']]
    result['columns']=['source',*weights,'target']
    (out/'holdout-report.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    print('protected_holdout_json='+json.dumps(result,allow_nan=False),flush=True)
    # Only the preselected candidate may pass. Do not select on the test set.
    if not result['preselected_gate']:raise SystemExit('preselected model failed independent quality gate')
if __name__=='__main__':
    a=argparse.ArgumentParser();sub=a.add_subparsers(dest='mode',required=True)
    t=sub.add_parser('train')
    for n in ('initial','old','failed','environment','out'):t.add_argument(n,type=Path)
    t.add_argument('--steps',type=int,default=2000)
    t=sub.add_parser('test')
    for n in ('initial','frozen','scenes','out'):t.add_argument(n,type=Path)
    x=a.parse_args()
    if x.mode=='train':train(x.initial,x.old,x.failed,x.environment,x.out,x.steps)
    else:test(x.initial,x.frozen,x.scenes,x.out)
