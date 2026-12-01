"""Shift-equivariant, one-pass multiscale tone and detail student.
Inspired by multiscale neural rendering, independently trained; no vendor
weights, semantic mask, downsampled residual field or temporal history.
"""
import argparse,json,hashlib,runpy
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
P=runpy.run_path(str(HERE/'nr-pyramid-student.py'));R,V,M=P['R'],P['V'],P['M']
O=runpy.run_path(str(HERE/'nr-residual-student.py'))
NAMES=R['NAMES'];LIM=np.array([.15,.15,.15,.30],'f4');WIDTHS=(6,8,12)
def prepare(d,p0=None):
    h,w=V['shape'](d);x=d['x'].reshape(h,w,3);pad=np.pad(x,((7,7),(7,7),(0,0)),mode='edge')
    def at(dy,dx):return pad[7+dy:7+dy+h,7+dx:7+dx+w]
    means=[]
    for rad in (1,3,7):
        # Four axial samples, no phase-dependent pooling.
        means.append((at(-rad,0)+at(0,-rad)+at(0,rad)+at(rad,0))*.25)
    local=np.maximum.reduce([np.max(np.abs(at(dy,dx)-x),2) for dy in (-1,0,1) for dx in (-1,0,1)])
    wide=np.maximum(np.max(np.abs(x-means[1]),2),np.max(np.abs(x-means[2]),2))
    edge=np.clip((.38-local)/.18,0,1)
    confidence=np.clip((local-.004)/.024,0,1)
    tone=edge*np.maximum(confidence,.35*np.clip((wide-.008)/.05,0,1))
    structure=edge*confidence
    diff=x-means[0];dist=np.sum(diff**2,axis=-1,keepdims=True)
    high=np.clip(diff,-.12,.12)*np.clip(1.-dist/.06,0,1)
    feats=np.concatenate([x-.5,*[v-.5 for v in means]],-1).reshape(-1,12).astype('f4')
    yy,xx=np.indices((h,w));interior=((yy>=8)&(yy<h-8)&(xx>=8)&(xx<w-8)).ravel()
    pools=[np.flatnonzero(d['mask']&(d['idx']==i)&interior) for i in range(1,9)]
    bg=np.flatnonzero(~d['mask']&interior)
    if len(bg):pools.extend([bg,bg])
    if 'ui' in d and d['ui'].any():pools.append(np.flatnonzero(d['ui']))
    a=dict(d=d,features=feats,tone=tone.ravel(),structure=structure.ravel(),high=high.reshape(-1,3),pools=[p for p in pools if len(p)])
    if p0 is not None:a['baseline']=R['predict'](R['prepare'](d,True),p0)
    return a
def init(width,seed):
    r=np.random.default_rng(seed)
    return [r.normal(0,.1,(12,width)).astype('f4'),np.zeros(width,'f4'),r.normal(0,.015,(width,4)).astype('f4'),np.zeros(4,'f4')]
def forward(a,p,i,tone=1.,structure=1.):
    W,b,Vh,c=p;f=a['features'][i];h=np.maximum(f@W+b,0);raw=h@Vh+c
    r=np.clip(raw,-LIM,LIM)
    delta=r[:,:3]*a['tone'][i,None]*tone
    delta+=r[:,3,None]*a['structure'][i,None]*a['high'][i]*structure
    pre=a['d']['x'][i]+delta
    return np.clip(pre,0,1),pre,(f,h,raw)
def gradient(a,p,i):
    out,pre,(f,h,raw)=forward(a,p,i)
    d=a['d'];x=d['x'][i];y=d['y'][i];b=a['baseline'][i];err=out-y
    ref=np.abs(x-y);baseline=np.abs(b-y)
    bg=~d['mask'][i];critical=np.isin(d['idx'][i],[1,4,5,7,8])
    wt=np.where(bg,5.,np.where(critical,2.,1.)).astype('f4')[:,None]
    ui=d.get('ui',np.zeros(len(d['x']),bool))[i,None]
    worse=np.maximum(np.abs(err)-baseline-.0005,0)
    unsafe=np.maximum(np.abs(err)-ref-.0005,0)
    preserve=np.where(ref<.006,wt*2.,0)+np.where(bg[:,None],6.,0.)+ui*20.
    e=2*(wt*err+4*wt*worse*np.sign(err)+2*wt*unsafe*np.sign(err)+preserve*(out-x))/err.size
    e*=((pre>0)&(pre<1))
    eout=np.concatenate([e*a['tone'][i,None],(e*a['high'][i]).sum(1,keepdims=True)*a['structure'][i,None]],1)
    dz=eout*(np.abs(raw)<LIM);dh=(dz@p[2].T)*(h>0)
    return [f.T@dh,dh.sum(0),h.T@dz,dz.sum(0)]
def fit(data,p0,width,seed,steps):
    p=init(width,seed);r=np.random.default_rng(seed+100);items=[prepare(d,p0) for d in data]
    m=[np.zeros_like(v) for v in p];v=[np.zeros_like(v) for v in p]
    for step in range(1,steps+1):
        a=items[r.integers(len(items))];i=np.concatenate([r.choice(pool,32) for pool in a['pools']])
        for z,mm,vv,g in zip(p,m,v,gradient(a,p,i)):
            mm*=.9;mm+=.1*g;vv*=.999;vv+=.001*g*g
            z-=.001*(mm/(1-.9**step))/(np.sqrt(vv/(1-.999**step))+1e-8)
    return p
def predict(a,p,tone=1.,structure=1.):
    x=a['d']['x'];result=np.empty_like(x)
    for start in range(0,len(x),8192):
        i=np.arange(start,min(start+8192,len(x)));result[i]=forward(a,p,i,tone,structure)[0]
    assert np.isfinite(result).all()
    return result
def eval_model(d,p0,p,controls=False):
    a=prepare(d,p0);out=predict(a,p);r=P['regions'](d,out);b=P['regions'](d,a['baseline'])
    h,w=V['shape'](d);orig=(out-d['x']).reshape(h,w,3);base=(a['baseline']-d['x']).reshape(h,w,3);phase=[];phase0=[]
    for dy,dx in ((0,1),(1,0),(1,1),(2,2),(3,3),(7,7)):
        moved=O['shifted'](d,dy,dx);aa=prepare(moved,p0)
        pred=(predict(aa,p)-moved['x']).reshape(h,w,3)
        v=(aa['baseline']-moved['x']).reshape(h,w,3)
        for e,target in ((np.abs(pred[24+dy:h-24+dy,24+dx:w-24+dx]-orig[24:h-24,24:w-24]),phase),(np.abs(v[24+dy:h-24+dy,24+dx:w-24+dx]-base[24:h-24,24:w-24]),phase0)):
            target.append((float(e.mean()),float(np.quantile(e,.99))))
    result={'regions':r,'baseline':b,'phase':{'mean':float(np.mean([v[0] for v in phase])),'worst_p99':max(v[1] for v in phase)},'baseline_phase':{'mean':float(np.mean([v[0] for v in phase0])),'worst_p99':max(v[1] for v in phase0)}}
    if 'ui' in d:
        u=d['ui'];result['overlay']={'candidate_mae':float(np.abs(out[u]-d['y'][u]).mean()),'baseline_mae':float(np.abs(a['baseline'][u]-d['y'][u]).mean())}
    if controls:
        np.testing.assert_array_equal(predict(a,p,0.,0.),d['x'])
        # Exact identity on flat neighborhoods and all-off.
        flat=(a['tone']==0)&(a['structure']==0)
        np.testing.assert_array_equal(out[flat],d['x'][flat])
        result['controls']={'zero_exact':True,'flat_exact':True}
    return result,out
def pack(p,width,seed):
    w=np.concatenate([v.ravel() for v in p]).astype('<f4')
    return {'architecture':'full-resolution axial multiscale, tone RGB and structure gain','width':width,'parameters':len(w),'nominal_mac_per_output_pixel':16*width,'weights':w.tolist(),'sha256':hashlib.sha256(w.tobytes()).hexdigest(),'seed':seed,'runtime_approved':False,'geometry_required':False}
def unpack(m):
    w=np.asarray(m['weights'],'<f4');n=m['width'];assert n in WIDTHS and len(w)==17*n+4 and hashlib.sha256(w.tobytes()).hexdigest()==m['sha256']
    return [w[:12*n].reshape(12,n),w[12*n:13*n],w[13*n:17*n].reshape(n,4),w[17*n:]]
def train(base,archives,out,steps):
    p0=P['baseline'](base);old=[d for path in archives for d in P['archive'](path)]
    data=[d for d in old if d['meta']['split']=='train'];val=[d for d in old if d['meta']['split']!='train']
    assert len({d['meta']['source']['scene_sha256'] for d in old})==len(old)
    data=data+[O['overlay'](d,9900+i) for i,d in enumerate(data[:4])]
    val=val+[O['overlay'](d,9990+i) for i,d in enumerate(val[-2:])]
    out.mkdir(parents=True,exist_ok=False);r={'seen_hashes':[d['meta']['source']['scene_sha256'] for d in old],'models':{},'runtime_approved':False}
    for width in WIDTHS:
        trials=[]
        for seed in (10201,10202):
            p=fit(data,p0,width,seed,steps);rows=[eval_model(d,p0,p)[0] for d in val]
            loss=float(np.mean([O['score'](m) for m in rows]));trials.append((loss,seed,p,rows))
        loss,seed,p,rows=min(trials,key=lambda v:v[0]);pkg=pack(p,width,seed);name=f'axial{width}'
        (out/(name+'.json')).write_text(json.dumps(pkg,indent=2,allow_nan=False))
        r['models'][name]={'score':loss,'sha256':pkg['sha256'],'parameters':pkg['parameters'],'nominal_mac_per_output_pixel':pkg['nominal_mac_per_output_pixel'],'validation':rows}
        print('nr_axial_validation',name,loss,flush=True)
    r['selected']=min(r['models'],key=lambda n:r['models'][n]['score'])
    (out/'training-report.json').write_text(json.dumps(r,indent=2,allow_nan=False))
def test(base,frozen,root,out):
    p0=P['baseline'](base);t=json.loads((frozen/'training-report.json').read_text());data=P['new_scenes'](root,'test')
    assert not set(d['meta']['source']['scene_sha256'] for d in data)&set(t['seen_hashes'])
    models={}
    for n,v in t['models'].items():
        pkg=json.loads((frozen/(n+'.json')).read_text());assert pkg['sha256']==v['sha256'];models[n]=unpack(pkg)
    out.mkdir(parents=True,exist_ok=False);r={'selected':t['selected'],'scenes':{},'gates':{},'runtime_approved':False}
    for index,d in enumerate(data):
        for suffix,dd in (('clean',d),('overlay',O['overlay'](d,10600+index))):
            a=prepare(dd,p0);imgs=[dd['x'],a['baseline']];rows={}
            for n,p in models.items():
                rows[n],img=eval_model(dd,p0,p,True);imgs.append(img)
            imgs.append(dd['y']);h,w=V['shape'](dd);name=d['name']+'-'+suffix
            r['scenes'][name]=rows
            Image.fromarray(np.uint8(np.clip(np.concatenate([v.reshape(h,w,3) for v in imgs],1),0,1)*255+.5)).save(out/(name+'.png'))
    for n in models:
        checks=[]
        for m in (v[n] for v in r['scenes'].values()):
            v=m['regions'];b=m['baseline']
            checks.append(v['foreground']['model_mae']<b['foreground']['model_mae'] and all(v[k]['model_mae']<=min(b[k]['model_mae'],v[k]['identity_mae'])+.001 for k in ('background','skin_proxy','metal','stone','foliage','water_proxy') if k in v) and m['phase']['mean']<=.00001 and m['phase']['worst_p99']<=.0001 and m.get('overlay',{}).get('candidate_mae',0)<=m.get('overlay',{}).get('baseline_mae',0)+.001)
        r['gates'][n]=all(checks)
    r['columns']=['source','frozen_rgb_texture_guard',*models,'target']
    (out/'report.json').write_text(json.dumps(r,indent=2,allow_nan=False))
    print('nr_axial_holdout_json='+json.dumps(r,allow_nan=False),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='mode',required=True)
    t=sub.add_parser('train');t.add_argument('base',type=Path);t.add_argument('out',type=Path);t.add_argument('archives',type=Path,nargs='+');t.add_argument('--steps',type=int,default=3000)
    h=sub.add_parser('test')
    for n in ('base','frozen','scenes','out'):h.add_argument(n,type=Path)
    a=p.parse_args()
    if a.mode=='train':train(a.base,a.archives,a.out,a.steps)
    else:test(a.base,a.frozen,a.scenes,a.out)
