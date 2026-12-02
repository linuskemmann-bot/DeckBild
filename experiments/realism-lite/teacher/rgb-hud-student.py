"""RGB protection fine-tuning, original DeckBild 388-weight model only.
Earlier failed holdouts are development data. Separate new layouts are blind.
Training labels are privileged; inference uses RGB exclusively. No runtime approval.
"""
import argparse,json,hashlib,runpy,zipfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
HERE=Path(__file__).parent
R=runpy.run_path(str(HERE/'rgb-environment-student.py'));V=R['V']
O=runpy.run_path(str(HERE/'nr-residual-student.py'))
SPECS={'hud_guard':(8.,4.,.25,8.),'hud_strong':(8.,4.,.25,16.),'hud_preserve':(8.,4.,.25,32.)}
def shifted(d,dy,dx):
    m=V['shifted'](d,dy,dx)
    if 'ui' in d:
        h,w=V['shape'](d);m['ui']=np.roll(d['ui'].reshape(h,w),(dy,dx),(0,1)).ravel()
    return m
def hud(d,seed,style):
    h,w=V['shape'](d);rng=np.random.default_rng(seed);im=Image.new('RGBA',(w,h));draw=ImageDraw.Draw(im)
    if style=='bars':
        for y in (int(rng.integers(10,24)),h-29):
            x=int(rng.integers(12,64));width=int(rng.integers(50,100))
            draw.rectangle((x,y,x+width,y+9),fill=(15,17,22,210))
            draw.rectangle((x+1,y+1,x+width//2,y+8),fill=(int(rng.integers(80,240)),30,35,255))
        draw.text((w-85,12),'48  /  60',fill=(240,240,240,255))
    elif style=='panel':
        x=int(rng.integers(10,55));y=int(rng.integers(12,35))
        draw.rounded_rectangle((x,y,x+88,y+38),radius=4,fill=(14,18,24,165))
        draw.text((x+6,y+5),'OBJECTIVE',fill=(250,235,180,255))
        draw.text((x+6,y+18),'Find the way',fill=(210,210,210,235))
        draw.ellipse((w-43,h-43,w-12,h-12),outline=(235,235,235,230),width=2)
    elif style=='icons':
        x=w-48;y=int(rng.integers(15,35))
        for j in range(3):
            draw.rounded_rectangle((x,y+20*j,x+15,y+20*j+15),radius=3,fill=(35,35,40,180),outline=(228,198,120,255))
            draw.line((x+4,y+20*j+7,x+11,y+20*j+7),fill=(255,255,255,255),width=2)
        draw.text((12,h-24),'ITEM  +  2',fill=(235,235,235,255))
    elif style=='radial':
        # Held-out overlay geometry (not used by training).
        cx,cy=w-38,38
        draw.ellipse((cx-22,cy-22,cx+22,cy+22),fill=(8,12,19,155),outline=(245,235,205,255),width=2)
        for k in range(4):
            q=((cx,cy-16),(cx+16,cy),(cx,cy+16),(cx-16,cy))[k]
            draw.rectangle((q[0]-2,q[1]-2,q[0]+2,q[1]+2),fill=(225,225,225,255))
        draw.text((w//2-36,h-21),'NEW OBJECTIVE',fill=(250,235,191,255))
    else:raise ValueError(style)
    a=np.asarray(im,dtype='f4')/255;alpha=a[...,3,None].reshape(-1,1);rgb=a[...,:3].reshape(-1,3)
    return {**d,'name':d['name']+'-hud-'+style,'x':d['x']*(1-alpha)+rgb*alpha,'y':d['y']*(1-alpha)+rgb*alpha,'ui':alpha[:,0]>0}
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
    a['ui_pool']=np.flatnonzero(d.get('ui',np.zeros(len(x),bool))&inside)
    return a
def grad(a,i,out,spec):
    metal,protect,preserve,ui_weight=spec;d=a['d'];x=d['x'][i];y=d['y'][i]
    ui=d.get('ui',np.zeros(len(d['x']),bool))[i]
    y=np.where(ui[:,None],x,y);err=out-y
    ref=np.abs(x-y);idx=d['idx'][i];bg=~d['mask'][i]
    critical=bg|np.isin(idx,[4,5,7,8]);m=(idx==4)&~bg
    importance=np.where(ui,ui_weight,np.where(m,metal,np.where(critical,protect,1.))).astype('f4')[:,None]
    excess=np.maximum(np.abs(err)-ref-.00025,0)
    # Strong asymmetric loss on actual protected-region regressions, not a
    # claim that these labels can be recognized by the game-time model.
    reg=np.where((critical|ui)[:,None],importance*12.,3.)
    identity=np.where(critical[:,None],preserve*importance,0.)+np.where(ref<.006,2.5,0.)+np.where(ui[:,None],ui_weight*4.,0.)
    return (2*(importance*err+reg*excess*np.sign(err)+identity*(out-x))/err.size).astype('f4')
def train_one(items,initial,spec,steps,seed):
    p=[v.copy() for v in initial];rng=np.random.default_rng(seed)
    mom=[np.zeros_like(v) for v in p];var=[np.zeros_like(v) for v in p]
    views=[(prepare(d),[(dy,dx,prepare(shifted(d,dy,dx))) for dy,dx in ((0,1),(1,0),(1,1))]) for d in items]
    for step in range(1,steps+1):
        a,bv=views[rng.integers(len(views))];dy,dx,b=bv[rng.integers(len(bv))]
        pools=a['full_pools'];sample=[rng.choice(pool,24) for pool in pools]
        for name,n in (('metal_pool',96),('protect_pool',64),('ui_pool',160)):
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
        moved=shifted(d,dy,dx);v=(R['predict'](prepare(moved),p)-moved['x']).reshape(h,w,3)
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
def previous_model(path):
    with zipfile.ZipFile(path) as z:
        def read(n):
            hits=[x for x in z.namelist() if x==n or x.endswith('/'+n)];assert len(hits)==1
            return json.loads(z.read(hits[0]))
        report=read('training-report.json');name=report['selected_by_development'];assert name=='metal_guard'
        pack=read(name+'.json');assert pack['sha256']==report['models'][name]['sha256']
    return pack,V['unpack'](pack)
def train(initial,previous,old,failed,environment,newfailed,out,steps):
    pkg,_=model(initial);start,p=previous_model(previous);all_old=R['load_archive'](old)
    # Use distinct old scenes, actual previously failed scenes, and both
    # previously seen environmental holdouts; none are independent tests.
    old_train=[d for d in all_old if d['meta']['split']=='train']
    assert len(old_train)>=2
    old_train=sorted(old_train,key=lambda d:int(np.count_nonzero(d['idx']==4)),reverse=True)[:2]
    failed_data=R['load_archive'](failed);env=R['load_archive'](environment)
    assert len(failed_data)==2 and len(env)>=2
    new_data=R['load_archive'](newfailed);assert len(new_data)==2
    raw=old_train+failed_data+env[:2]+new_data
    items=[quantized(d) for d in raw]
    hashes=[source_hash(d) for d in items];assert len(hashes)==len(set(hashes))
    for i,d in enumerate(raw):
        kind=('bars','panel','icons','standard')[i%4]
        o=O['overlay'](d,13210+i) if kind=='standard' else hud(d,13210+i,kind)
        items.append(quantized({**o,'name':d['name']+'-train-'+kind}))
    out.mkdir(parents=True,exist_ok=False)
    report={'runtime_approved':False,'original_sha256':pkg['sha256'],'previous_sha256':start['sha256'],'development_hashes':hashes,'development_scenes':[d['name'] for d in items],'models':{}}
    for i,(name,spec) in enumerate(SPECS.items()):
        weights=train_one(items,p,spec,steps,12601+i)
        pack=V['package'](weights,(2,12,0,True),12601+i)
        pack.update(rgb_only=True,texture_guard=True,soft_reconstruction=True,protection_spec=list(spec))
        rows=[]
        for d in items:
            m,img=metrics(d,weights);ph=phase(d,weights,img);rows.append({'name':d['name'],'regions':m,'phase':ph,'score':score(m,ph)})
        report['models'][name]={'sha256':pack['sha256'],'development':rows,'score':max(r['score'] for r in rows)}
        (out/(name+'.json')).write_text(json.dumps(pack,indent=2,allow_nan=False))
    report['selected_by_development']=min(report['models'],key=lambda n:report['models'][n]['score'])
    (out/'training-report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print('protected_selection='+report['selected_by_development'],flush=True)
def test(initial,previous,frozen,scenes,out):
    report=json.loads((frozen/'training-report.json').read_text());pkg,p=model(initial)
    ds=[V['load'](q,q.parent.name) for q in sorted(scenes.glob('*/pair.npz'))]
    assert len(ds)==2 and all(d['meta']['split']=='test' for d in ds)
    hashes=[source_hash(d) for d in ds];assert len(set(hashes))==2 and not set(hashes)&set(report['development_hashes'])
    prev,pp=previous_model(previous);assert prev['sha256']==report['previous_sha256']
    weights={'frozen_original':p,'previous_preselected':pp}
    for name,row in report['models'].items():
        pack=json.loads((frozen/(name+'.json')).read_text());assert pack['sha256']==row['sha256'];weights[name]=V['unpack'](pack)
    out.mkdir(parents=True,exist_ok=False);result={'runtime_approved':False,'preselected':report['selected_by_development'],'holdout_hashes':hashes,'cases':{},'gates':{}}
    for i,d in enumerate(ds):
        for label,dd in [('clean',d),('overlay',O['overlay'](d,13700+i)),('radial',hud(d,13800+i,'radial'))]:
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
    for n in ('initial','previous','old','failed','environment','newfailed','out'):t.add_argument(n,type=Path)
    t.add_argument('--steps',type=int,default=2000)
    t=sub.add_parser('test')
    for n in ('initial','previous','frozen','scenes','out'):t.add_argument(n,type=Path)
    x=a.parse_args()
    if x.mode=='train':train(x.initial,x.previous,x.old,x.failed,x.environment,x.newfailed,x.out,x.steps)
    else:test(x.initial,x.previous,x.frozen,x.scenes,x.out)
