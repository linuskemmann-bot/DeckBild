"""Frozen fine-path + trainable multiscale residual tone/structure heads.
Uses own previously verified weights, never NVIDIA weights. Context computed
once per coarse pixel in eventual GPU implementation; RGB-only input.
"""
import argparse,json,hashlib,runpy,zipfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
HERE=Path(__file__).parent
P=runpy.run_path(str(HERE/'nr-pyramid-student.py'));R,V,M=P['R'],P['V'],P['M']
NAMES=R['NAMES']
SPECS={'coarse_only':(0,16,24),'dual_scale':(8,16,24),'dual_scale_wide':(8,24,32)}
RESLIM=np.array([.055,.055,.055,.15],'f4');TOTAL=np.array([.155,.155,.155,.40],'f4')
def overlay(d,seed):
    h,w=V['shape'](d);im=Image.new('RGBA',(w,h));draw=ImageDraw.Draw(im);rng=np.random.default_rng(seed)
    x=int(rng.integers(8,24));y=int(rng.integers(7,18))
    draw.rounded_rectangle((x,y,x+70,y+19),radius=3,fill=(10,14,20,190))
    draw.text((x+4,y+3),'QUEST  124',fill=(245,235,191,255))
    draw.rectangle((w-65,h-17,w-10,h-10),fill=(20,20,20,220))
    draw.rectangle((w-65,h-17,w-27,h-10),fill=(180,20,30,255))
    cx,cy=w//2,h//2;draw.line((cx-6,cy,cx-2,cy),fill=(255,255,255,255));draw.line((cx+2,cy,cx+6,cy),fill=(255,255,255,255))
    a=np.asarray(im,dtype='f4')/255.;alpha=a[...,3,None].reshape(-1,1);rgb=a[...,:3].reshape(-1,3)
    # UI is identical in source and target; it is not an inference input mask.
    return {**d,'x':d['x']*(1-alpha)+rgb*alpha,'y':d['y']*(1-alpha)+rgb*alpha,'ui':alpha[:,0]>0}
def shifted(d,dy,dx):
    a=P['shift'](d,dy,dx)
    if 'ui' in d:
        h,w=V['shape'](d);a['ui']=np.roll(d['ui'].reshape(h,w),(dy,dx),(0,1)).ravel()
    return a
def prepare(d,p0):
    a=R['prepare'](d,True);low=a['low'];lh,lw=low.shape[:2]
    base=np.clip(M['forward'](a,p0)[0],-P['LIM'],P['LIM']).astype('f2').astype('f4')
    mid=M['area'](low,2).astype('f2').astype('f4');coarse=M['area'](mid,2).astype('f2').astype('f4')
    a.update(base=base,mid=P['patch'](mid-.5),deep=P['patch'](coarse-.5))
    a['mi'],a['mw']=M['links'](lh,lw,*mid.shape[:2]);a['ci'],a['cw']=M['links'](lh,lw,*coarse.shape[:2])
    if 'ui' in d and d['ui'].any():a['full_pools']=[*a['full_pools'],np.flatnonzero(d['ui'])]
    a['reference']=R['predict'](a,p0)
    return a
def init(spec,seed):
    m,c,b=spec;r=np.random.default_rng(seed)
    shapes=[(27,m),(m,),(m,4),(4,),(27,c),(c,),(c,b),(b,),(b,c),(c,),(c,4),(4,)]
    p=[r.normal(0,.05,sh).astype('f4') if len(sh)==2 else np.zeros(sh,'f4') for sh in shapes]
    # Start at exact frozen model. Learn the output heads first.
    p[2].fill(0);p[10].fill(0)
    return p
def forward(a,p,i,scale=1.,tone=1.,structure=1.):
    U,d,Vh,v,Q,e,A,j,B,k,H,g=p
    ids=a['full_ids'][i];flat=ids.ravel()
    m=a['mid'][a['mi'][flat]];c=a['deep'][a['ci'][flat]]
    hm=np.maximum(m@U+d,0)
    hc=np.maximum(c@Q+e,0);hb=np.maximum(hc@A+j,0);hd=np.maximum(hc+hb@B+k,0)
    mw=a['mw'][flat,:,None];cw=a['cw'][flat,:,None]
    rm=hm@Vh+v if U.shape[1] else np.zeros((*hm.shape[:2],4),'f4')
    rd=hd@H+g
    raw=(rm*mw).sum(1)+(rd*cw).sum(1)
    res=np.clip(raw,-RESLIM,RESLIM)*scale
    total=np.clip(a['base'][flat]+res,-TOTAL,TOTAL)
    stored=total.astype('f2').astype('f4').reshape(len(i),4,4)
    coeff=a['coef'][i];v=(coeff[...,None]*stored).sum(1)
    x=a['d']['x'][i];high=a['high'][i]
    delta=tone*v[:,:3];delta+=structure*v[:,3,None]*high
    pre=x+delta
    return np.clip(pre,0,1),pre,(m,c,hm,hc,hb,hd,mw,cw,raw,total,coeff,high)
def backward(p,err,pre,state):
    U,d,Vh,v,Q,e,A,j,B,k,H,g=p
    m,c,hm,hc,hb,hd,mw,cw,raw,total,coef,high=state
    err=err*((pre>0)&(pre<1));eout=np.concatenate([err,(err*high).sum(1,keepdims=True)],1)
    dr=(eout[:,None,:]*coef[...,None]).reshape(-1,4)*(np.abs(raw)<RESLIM)*(np.abs(total)<TOTAL)
    em=dr[:,None,:]*mw;ec=dr[:,None,:]*cw
    dhm=(em@Vh.T)*(hm>0)
    dhd=(ec@H.T)*(hd>0);dhb=(dhd@B.T)*(hb>0);dhc=(dhd+dhb@A.T)*(hc>0)
    mn=U.shape[1];cn=Q.shape[1];bn=A.shape[1]
    return [m.reshape(-1,27).T@dhm.reshape(-1,mn) if mn else np.zeros_like(U),dhm.sum((0,1)),
            hm.reshape(-1,mn).T@em.reshape(-1,4) if mn else np.zeros_like(Vh),em.sum((0,1)) if mn else np.zeros_like(v),
            c.reshape(-1,27).T@dhc.reshape(-1,cn),dhc.sum((0,1)),
            hc.reshape(-1,cn).T@dhb.reshape(-1,bn),dhb.sum((0,1)),
            hb.reshape(-1,bn).T@dhd.reshape(-1,cn),dhd.sum((0,1)),
            hd.reshape(-1,cn).T@ec.reshape(-1,4),ec.sum((0,1))]
def gradient(a,i,out):
    d=a['d'];x=d['x'][i];y=d['y'][i];b=a['reference'][i];err=out-y
    base=np.abs(b-y);identity=np.abs(x-y)
    bg=~d['mask'][i];critical=np.isin(d['idx'][i],[1,4,5,7,8])
    wt=np.where(bg,6.,np.where(critical,2.,1.)).astype('f4')[:,None]
    worse=np.maximum(np.abs(err)-base-.0005,0)
    unsafe=np.maximum(np.abs(err)-identity-.0005,0)
    preserve=np.where(identity<.006,wt*2.,0)+np.where(bg[:,None],10.,0.)
    ui=d.get('ui',np.zeros(len(d['x']),bool))[i,None]
    return (2*(wt*err+5*wt*worse*np.sign(err)+3*wt*unsafe*np.sign(err)+preserve*(out-x)+ui*20*(out-x))/err.size).astype('f4')
def fit(items,p0,spec,seed,steps):
    p=init(spec,seed);r=np.random.default_rng(seed+100)
    mom=[np.zeros_like(v) for v in p];var=[np.zeros_like(v) for v in p]
    # Two aligned translations, precomputed to limit memory.
    data=[(prepare(d,p0),[(dy,dx,prepare(shifted(d,dy,dx),p0)) for dy,dx in ((0,1),(1,0))]) for d in items]
    for step in range(1,steps+1):
        a,views=data[r.integers(len(data))];dy,dx,b=views[r.integers(len(views))]
        pools=a['full_pools'];i=np.concatenate([r.choice(pool,24) for pool in pools]);h,w=V['shape'](a['d'])
        # Overlay can touch boundaries; exclude wrapped samples.
        i=i[((i//w+dy)<h)&((i%w+dx)<w)];j=i+dy*w+dx
        x=a['d']['x'][i];xx=b['d']['x'][j];np.testing.assert_array_equal(x,xx)
        o,pre,s=forward(a,p,i);ob,preb,sb=forward(b,p,j)
        phase=5*((o-x)-(ob-xx))/o.size
        ga=backward(p,gradient(a,i,o)+phase,pre,s);gb=backward(p,gradient(b,j,ob)-phase,preb,sb)
        for v,m,q,g,h in zip(p,mom,var,ga,gb):
            z=(g+h)*.5;m*=.9;m+=.1*z;q*=.999;q+=.001*z*z
            v-=.0006*(m/(1-.9**step))/(np.sqrt(q/(1-.999**step))+1e-8)
    return p
def predict(a,p,scale=1.,tone=1.,structure=1.):
    x=a['d']['x'];result=np.empty_like(x)
    for start in range(0,len(x),2048):
        i=np.arange(start,min(start+2048,len(x)));result[i]=forward(a,p,i,scale,tone,structure)[0]
    assert np.isfinite(result).all()
    return result
def eval_model(d,p0,p,controls=False):
    a=prepare(d,p0);out=predict(a,p);r=P['regions'](d,out);base=P['regions'](d,a['reference'])
    h,w=V['shape'](d);orig=(out-d['x']).reshape(h,w,3);phase=[]
    for dy,dx in ((0,1),(1,0),(1,1),(2,2),(3,3)):
        moved=shifted(d,dy,dx);b=prepare(moved,p0)
        correction=(predict(b,p)-moved['x']).reshape(h,w,3)
        e=np.abs(correction[24+dy:h-24+dy,24+dx:w-24+dx]-orig[24:h-24,24:w-24])
        phase.append((float(e.mean()),float(np.quantile(e,.99))))
    res={'regions':r,'baseline':base,'phase':{'mean':float(np.mean([v[0] for v in phase])),'worst_p99':max(v[1] for v in phase)}}
    if 'ui' in d:
        u=d['ui'];res['overlay']={'baseline_mae':float(np.abs(a['reference'][u]-d['y'][u]).mean()),'candidate_mae':float(np.abs(out[u]-d['y'][u]).mean()),'edit_p99':float(np.quantile(np.abs(out[u]-d['x'][u]),.99))}
    if controls:
        np.testing.assert_array_equal(predict(a,p,0.),a['reference'])
        np.testing.assert_array_equal(predict(a,p,1.,0.,0.),d['x'])
        res['controls']={'residual_off_exact_baseline':True,'all_off_exact_source':True}
    return res,out
def score(m):
    r=m['regions'];b=m['baseline']
    reg=sum(max(0,r[k]['model_mae']-min(r[k]['identity_mae'],b[k]['model_mae'])-.001) for k in ('background','skin_proxy','metal','stone','foliage','water_proxy') if k in r)
    return r['foreground']['model_mae']/max(b['foreground']['model_mae'],1e-6)+80*reg+10*m['phase']['mean']+2*m['phase']['worst_p99']+20*max(0,m.get('overlay',{}).get('candidate_mae',0)-m.get('overlay',{}).get('baseline_mae',0))
def pack(p,spec):
    m,c,b=spec;w=np.concatenate([v.ravel() for v in p]).astype('<f4')
    mac=(27*m+4*m)/4+(27*c+c*b+b*c+4*c)/16
    return {'architecture':'frozen fine RGB + coarse residual tone and structure heads','spec':list(spec),'parameters':len(w),'additional_mac_per_low_pixel':mac,'total_nominal_mac_per_low_pixel':372+mac,'shapes':[list(v.shape) for v in p],'weights':w.tolist(),'sha256':hashlib.sha256(w.tobytes()).hexdigest(),'base_sha256':'639ca9b26261cfb9b8f6e24f9f4154f39490c93ef364b81ace1df2ac5088e5ca','runtime_approved':False}
def unpack(m):
    w=np.asarray(m['weights'],'<f4');assert hashlib.sha256(w.tobytes()).hexdigest()==m['sha256']
    sizes=[int(np.prod(s)) for s in m['shapes']];assert sum(sizes)==len(w)
    return [v.reshape(s) for v,s in zip(np.split(w,np.cumsum(sizes)[:-1]),m['shapes'])]
def train(base,archives,out,steps):
    p0=P['baseline'](base);old=[d for path in archives for d in P['archive'](path)]
    data=[d for d in old if d['meta']['split']=='train'];val=[d for d in old if d['meta']['split']!='train']
    assert len({d['meta']['source']['scene_sha256'] for d in old})==len(old)
    # Overlay variants share scene identity and are kept in the same split.
    data=data+[overlay(d,8200+i) for i,d in enumerate(data[:3])]
    val=val+[overlay(d,8300+i) for i,d in enumerate(val[-2:])]
    out.mkdir(parents=True,exist_ok=False);r={'seen_hashes':[d['meta']['source']['scene_sha256'] for d in old],'models':{},'runtime_approved':False}
    for n,spec in SPECS.items():
        p=fit(data,p0,spec,8501,steps);rows=[eval_model(d,p0,p)[0] for d in val]
        pkg=pack(p,spec);loss=float(np.mean([score(m) for m in rows]))
        (out/(n+'.json')).write_text(json.dumps(pkg,indent=2,allow_nan=False))
        r['models'][n]={'score':loss,'sha256':pkg['sha256'],'parameters':pkg['parameters'],'additional_mac':pkg['additional_mac_per_low_pixel'],'validation':rows}
        print('nr_residual_validation',n,loss,flush=True)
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
        for suffix,dd in (('clean',d),('overlay',overlay(d,9400+index))):
            a=prepare(dd,p0);imgs=[dd['x'],a['reference']];rows={}
            for n,p in models.items():
                rows[n],img=eval_model(dd,p0,p,True);imgs.append(img)
            imgs.append(dd['y']);h,w=V['shape'](dd);name=d['name']+'-'+suffix
            r['scenes'][name]=rows
            Image.fromarray(np.uint8(np.clip(np.concatenate([v.reshape(h,w,3) for v in imgs],1),0,1)*255+.5)).save(out/(name+'.png'))
    for n in models:
        checks=[]
        for m in (v[n] for v in r['scenes'].values()):
            v=m['regions'];b=m['baseline']
            checks.append(v['foreground']['model_mae']<b['foreground']['model_mae'] and all(v[k]['model_mae']<=min(b[k]['model_mae'],v[k]['identity_mae'])+.001 for k in ('background','skin_proxy','metal','stone','foliage','water_proxy') if k in v) and m['phase']['mean']<=.003 and m['phase']['worst_p99']<=.025 and m.get('overlay',{}).get('candidate_mae',0)<=m.get('overlay',{}).get('baseline_mae',0)+.001)
        r['gates'][n]=all(checks)
    r['columns']=['source','frozen_rgb_texture_guard',*models,'target']
    (out/'report.json').write_text(json.dumps(r,indent=2,allow_nan=False))
    print('nr_residual_holdout_json='+json.dumps(r,allow_nan=False),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='mode',required=True)
    t=sub.add_parser('train');t.add_argument('base',type=Path);t.add_argument('out',type=Path);t.add_argument('archives',type=Path,nargs='+');t.add_argument('--steps',type=int,default=3000)
    h=sub.add_parser('test')
    for n in ('base','frozen','scenes','out'):h.add_argument(n,type=Path)
    a=p.parse_args()
    if a.mode=='train':train(a.base,a.archives,a.out,a.steps)
    else:test(a.base,a.frozen,a.scenes,a.out)
