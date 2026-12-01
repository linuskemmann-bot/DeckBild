"""Train full-frame RGB-only material corrections. Labels are exclusively
supervision/evaluation: all model inputs and composition gates derive from RGB.
Use old observed holdout only as development data. Never approve installation.
"""
import argparse,io,json,runpy,zipfile,hashlib
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
V=runpy.run_path(str(HERE/'vnext-material-student.py'))
NAMES=('skin_proxy','fabric','leather','metal','stone','wood','foliage','water_proxy')
SPECS={'rgb_balanced':(1.,False),'rgb_protected':(4.,False),'rgb_texture_guard':(4.,True)}
def load_archive(path):
    with zipfile.ZipFile(path) as z:
        out=[]
        for name in sorted(n for n in z.namelist() if n.endswith('/pair.npz')):
            d=V['M']['LOAD'](z,name.rsplit('/',1)[0],'material')
            d['name']=name.split('/')[-2];out.append(d)
    if not out:raise ValueError('empty archive')
    return out
def prepare(d,guard):
    a=V['prepare']({**d,'mask':np.ones_like(d['mask'])},2)
    a['d']=d
    h,w=V['shape'](d)
    yy,xx=np.indices((h,w));interior=((yy>=8)&(yy<h-8)&(xx>=8)&(xx<w-8)).ravel()
    pools=[np.flatnonzero(d['mask']&(d['idx']==i)&interior) for i in range(1,9)]
    bg=np.flatnonzero(~d['mask']&interior)
    pools=[p for p in pools if len(p)]
    if len(bg):pools.extend([bg,bg])
    a['full_pools']=pools
    if guard:
        x=d['x'].reshape(h,w,3);pad=np.pad(x,((1,1),(1,1),(0,0)),mode='edge')
        local=np.maximum.reduce([np.max(np.abs(pad[j:j+h,k:k+w]-x),2) for j in range(3) for k in range(3)])
        # Soft texture confidence: no semantic mask, exact zero for flat RGB.
        # Also attenuate sharp edges; never claim HUD recognition.
        g=np.clip((local-.004)/.024,0,1)*np.clip((.38-local)/.18,0,1)
        a['coef']*=g.reshape(-1,1).astype('f4')
    return a
def grad(a,p,i,out,weight):
    d=a['d'];x=d['x'][i];y=d['y'][i];err=out-y;ref=np.abs(x-y)
    bg=~d['mask'][i];critical=np.isin(d['idx'][i],[4,5,7,8])
    importance=np.where(bg,weight,np.where(critical,2.,1.)).astype('f4')[:,None]
    excess=np.maximum(np.abs(err)-ref-.0005,0)
    # Strong identity loss for almost unchanged pixels, particularly sky.
    preserve=np.where(ref<.008,importance*3.,0)
    preserve+=np.where(bg[:,None],weight*2.,0)
    return (2*(importance*err+4*importance*excess*np.sign(err)+preserve*(out-x))/err.size).astype('f4')
def fit(items,spec,seed,steps):
    weight,guard=spec;p=V['init']((2,12,0,True),seed)
    rng=np.random.default_rng(seed+100)
    mom=[np.zeros_like(v) for v in p];var=[np.zeros_like(v) for v in p]
    shifts=((0,1),(1,0),(1,1),(2,1))
    training=[(prepare(d,guard),[(dy,dx,prepare(V['shifted'](d,dy,dx),guard)) for dy,dx in shifts]) for d in items]
    for step in range(1,steps+1):
        a,views=training[rng.integers(len(training))]
        dy,dx,b=views[rng.integers(len(views))]
        i=np.concatenate([rng.choice(pool,24) for pool in a['full_pools']])
        _,w=V['shape'](a['d']);j=i+dy*w+dx
        x=a['d']['x'][i];xx=b['d']['x'][j];np.testing.assert_array_equal(x,xx)
        o,pre,s=V['forward'](a,p,i);ob,preb,sb=V['forward'](b,p,j)
        phase=4*((o-x)-(ob-xx))/o.size
        ga=V['back'](a,p,i,grad(a,p,i,o,weight)+phase,s,pre)
        gb=V['back'](b,p,j,grad(b,p,j,ob,weight)-phase,sb,preb)
        for v,m,q,g,h in zip(p,mom,var,ga,gb):
            d=(g+h)*.5;m*=.9;m+=.1*d;q*=.999;q+=.001*d*d
            v-=.001*(m/(1-.9**step))/(np.sqrt(q/(1-.999**step))+1e-8)
    return p
def predict(a,p):
    x=a['d']['x'];result=np.empty_like(x)
    for start in range(0,len(x),8192):
        i=np.arange(start,min(len(x),start+8192));result[i]=V['forward'](a,p,i)[0]
    assert np.isfinite(result).all()
    return result
def eval_model(d,p,guard):
    a=prepare(d,guard);out=predict(a,p);x,y=d['x'],d['y'];mask=d['mask'];idx=d['idx']
    regions={name:mask&(idx==i) for i,name in enumerate(NAMES,1)}
    regions.update(foreground=mask,background=~mask)
    rows={}
    h,w=V['shape'](d)
    for n,r in regions.items():
        if not r.any():continue
        row=dict(pixels=int(r.sum()),identity_mae=float(np.abs(x[r]-y[r]).mean()),model_mae=float(np.abs(out[r]-y[r]).mean()),p99_change=float(np.quantile(np.abs(out[r]-x[r]),.99)))
        rr=r.reshape(h,w);edge=rr[:,:-1]&rr[:,1:]
        if edge.any():
            dx,dy,dp=[np.diff(v.reshape(h,w,3),axis=1) for v in (x,y,out)]
            row.update(identity_detail_mae=float(np.abs(dx[edge]-dy[edge]).mean()),model_detail_mae=float(np.abs(dp[edge]-dy[edge]).mean()))
        rows[n]=row
    orig=(out-x).reshape(h,w,3);phase=[]
    for dy,dx in ((0,1),(1,0),(1,1),(2,2),(3,3),(4,4)):
        moved=V['shifted'](d,dy,dx)
        correction=(predict(prepare(moved,guard),p)-moved['x']).reshape(h,w,3)
        e=np.abs(correction[24+dy:h-24+dy,24+dx:w-24+dx]-orig[24:h-24,24:w-24])
        phase.append((float(e.mean()),float(np.quantile(e,.99))))
    return {'regions':rows,'phase':{'mean':float(np.mean([v[0] for v in phase])),'worst_p99':max(v[1] for v in phase)}},out
def score(m):
    r=m['regions'];fg=r['foreground'];bg=r.get('background',{})
    regress=max(0,bg.get('model_mae',0)-bg.get('identity_mae',0)-.001)
    critical=sum(max(0,r[k]['model_mae']-r[k]['identity_mae']-.001) for k in ('metal','stone','foliage','water_proxy') if k in r)
    return fg['model_mae']/max(fg['identity_mae'],1e-6)+80*regress+30*critical+10*m['phase']['mean']+2*m['phase']['worst_p99']
def read_scenes(root,split):
    ds=[V['load'](p,p.parent.name) for p in sorted(root.glob('*/pair.npz'))]
    if not ds or any(d['meta']['split']!=split for d in ds):raise ValueError('bad split')
    return ds
def train(dev,seen,root,out,steps):
    old=load_archive(dev);prior=load_archive(seen)
    data=[d for d in old if d['meta']['split']=='train']+read_scenes(root/'train','train')
    val=[d for d in old if d['meta']['split']=='validation']+prior+read_scenes(root/'validation','validation')
    hashes=[d['meta']['source']['scene_sha256'] for d in data+val];assert len(set(hashes))==len(hashes)
    out.mkdir(parents=True,exist_ok=False)
    report={'train':[d['name'] for d in data],'validation':[d['name'] for d in val],'seen_hashes':hashes,'models':{},'runtime_approved':False}
    for name,spec in SPECS.items():
        trials=[]
        for seed in (5101,5102):
            p=fit(data,spec,seed,steps);rows=[eval_model(d,p,spec[1])[0] for d in val]
            trials.append((float(np.mean([score(r) for r in rows])),seed,p,rows))
        loss,seed,p,rows=min(trials,key=lambda v:v[0]);pkg=V['package'](p,(2,12,0,True),seed)
        pkg.update(rgb_only=True,texture_guard=spec[1],background_weight=spec[0])
        (out/(name+'.json')).write_text(json.dumps(pkg,indent=2,allow_nan=False))
        report['models'][name]={'score':loss,'sha256':pkg['sha256'],'validation':rows}
        print('rgb_only_validation',name,loss,flush=True)
    report['selected']=min(report['models'],key=lambda n:report['models'][n]['score'])
    (out/'training-report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
def test(frozen,root,out):
    r=json.loads((frozen/'training-report.json').read_text());ds=read_scenes(root,'test')
    hashes=[d['meta']['source']['scene_sha256'] for d in ds];assert len(set(hashes))==len(hashes) and not set(hashes)&set(r['seen_hashes'])
    models={}
    for n,v in r['models'].items():
        pkg=json.loads((frozen/(n+'.json')).read_text());assert pkg['sha256']==v['sha256']
        models[n]=(V['unpack'](pkg),pkg['texture_guard'])
    out.mkdir(parents=True,exist_ok=False);result={'selected':r['selected'],'scenes':{},'gates':{},'runtime_approved':False}
    for d in ds:
        rows={};imgs=[d['x']];h,w=V['shape'](d)
        for n,(p,g) in models.items():
            rows[n],img=eval_model(d,p,g);imgs.append(img)
        imgs.append(d['y']);result['scenes'][d['name']]=rows
        Image.fromarray(np.uint8(np.clip(np.concatenate([v.reshape(h,w,3) for v in imgs],1),0,1)*255+.5)).save(out/(d['name']+'.png'))
    for n in models:
        rs=[x[n] for x in result['scenes'].values()]
        result['gates'][n]=all(m['regions']['foreground']['model_mae']<m['regions']['foreground']['identity_mae'] and all(m['regions'][k]['model_mae']<=m['regions'][k]['identity_mae']+.001 for k in ('background','metal','stone','foliage','water_proxy') if k in m['regions']) and m['phase']['mean']<=.003 and m['phase']['worst_p99']<=.025 for m in rs)
    result['columns']=['source',*models,'target']
    (out/'holdout-report.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    print('rgb_only_holdout_json='+json.dumps(result,allow_nan=False),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='mode',required=True)
    t=sub.add_parser('train')
    for n in ('dev','seen','scenes','out'):t.add_argument(n,type=Path)
    t.add_argument('--steps',type=int,default=3000)
    h=sub.add_parser('test')
    for n in ('frozen','scenes','out'):h.add_argument(n,type=Path)
    a=p.parse_args()
    if a.mode=='train':train(a.dev,a.seen,a.scenes,a.out,a.steps)
    else:test(a.frozen,a.scenes,a.out)
