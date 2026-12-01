"""Independent NR-inspired hierarchical residual student.
Three spatial scales, nonlinear coarse bottleneck with skip, fine/coarse fusion,
separate tone and existing-structure controls. No NVIDIA weights/code used.
Training targets are controlled Blender renders, not DLSS output.
"""
import argparse,json,hashlib,runpy,zipfile,io
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
HERE=Path(__file__).parent
R=runpy.run_path(str(HERE/'rgb-environment-student.py'));V=R['V'];M=V['M']
NAMES=R['NAMES']
SPECS={'compact':(8,12,24,32,8),'balanced':(12,16,32,48,12),'geometry_guided':(8,12,24,32,8)}
LIM=np.array([.10,.10,.10,.25],'f4')
def archive(path):
    out=[]
    with zipfile.ZipFile(path) as z:
        for n in sorted(k for k in z.namelist() if k.endswith('/pair.npz')):
            with np.load(io.BytesIO(z.read(n)),allow_pickle=False) as a:
                meta=json.loads(str(a['metadata'].item()));x=a['input'];y=a['target'];m=a['valid']
                depth=a['depth'];normal=a['normal'];idx=a['object_index']
            assert x.shape==y.shape==normal.shape and x.shape[:2]==depth.shape==m.shape==idx.shape
            d=dict(x=x.reshape(-1,3),y=y.reshape(-1,3),mask=m.ravel(),idx=idx.ravel(),meta=meta,name=n.rsplit('/',2)[-2],depth=depth.ravel(),normal=normal.reshape(-1,3))
            if meta['asset_id'] in ('infinite-head-scan','artec-head-independent'):d['idx']=np.where(d['mask'],1,0)
            out.append(d)
    assert out
    return out
def shift(d,dy,dx):
    h,w=V['shape'](d)
    def roll(v):return np.roll(v.reshape(h,w,*v.shape[1:]),(dy,dx),(0,1)).reshape(v.shape)
    return {**d,**{k:roll(d[k]) for k in ('x','y','mask','idx','depth','normal')}}
def new_scenes(root,split):
    result=[]
    for p in sorted(root.glob('*/pair.npz')):
        with np.load(p,allow_pickle=False) as a:
            meta=json.loads(str(a['metadata'].item()))
            assert meta['split']==split
            result.append(dict(name=p.parent.name,meta=meta,x=a['input'].reshape(-1,3),y=a['target'].reshape(-1,3),mask=a['valid'].ravel(),idx=a['object_index'].ravel(),depth=a['depth'].ravel(),normal=a['normal'].reshape(-1,3)))
    assert result
    return result
def patch(x):
    h,w,c=x.shape;p=np.pad(x,((1,1),(1,1),(0,0)),mode='edge')
    return np.concatenate([p[j:j+h,i:i+w] for j in range(3) for i in range(3)],-1).reshape(-1,9*c).astype('f4')
def prepare(d,geometry):
    # RGB reconstruction/texture protection identical to frozen baseline.
    a=R['prepare'](d,True)
    h,w=V['shape'](d);low=a['low'];lh,lw=low.shape[:2]
    if lh%4 or lw%4:raise ValueError('pyramid requires divisible extents')
    rgb=low-.5
    if geometry:
        mask=d['mask'].reshape(h,w)
        depth=d['depth'].reshape(h,w)
        assert np.isfinite(depth).all() and np.isfinite(d['normal']).all()
        # Fixture geometry only. Real input contract must independently verify it.
        g=np.concatenate([np.where(mask,np.log1p(np.maximum(depth,0))/8,0)[...,None],d['normal'].reshape(h,w,3)*.5,mask[...,None].astype('f4')],-1)
        rgb=np.concatenate([rgb,M['area'](g,2)],-1)
    mid=M['area'](rgb,2).astype('f2').astype('f4')
    coarse=M['area'](mid,2).astype('f2').astype('f4')
    a.update(fine=patch(rgb),mid=patch(mid),deep=patch(coarse))
    a['mi'],a['mw']=M['links'](lh,lw,*mid.shape[:2]);a['ci'],a['cw']=M['links'](lh,lw,*coarse.shape[:2])
    return a
def init(spec,geometry,seed):
    f,m,c,b,z=spec;r=np.random.default_rng(seed);inp=72 if geometry else 27
    shapes=[(inp,f),(f,),(inp,m),(m,),(inp,c),(c,),(c,b),(b,),(b,c),(c,), (f+m+c,z),(z,),(z,4),(4,)]
    return [r.normal(0,.045 if i<12 else .008,sh).astype('f4') if len(sh)==2 else np.zeros(sh,'f4') for i,sh in enumerate(shapes)]
def forward(a,p,i,tone=1.,structure=1.):
    W,b,U,d,Q,e,A,j,B,k,F,l,H,g=p
    ids=a['full_ids'][i];flat=ids.ravel()
    f=a['fine'][flat];m=a['mid'][a['mi'][flat]];c=a['deep'][a['ci'][flat]]
    hf=np.maximum(f@W+b,0);hm=np.maximum(m@U+d,0)
    hc=np.maximum(c@Q+e,0);hb=np.maximum(hc@A+j,0);hd=np.maximum(hc+hb@B+k,0)
    mw=a['mw'][flat,:,None];cw=a['cw'][flat,:,None]
    mix=np.concatenate([hf,(hm*mw).sum(1),(hd*cw).sum(1)],-1)
    h=np.maximum(mix@F+l,0)
    raw=h@H+g
    stored=np.clip(raw,-LIM,LIM).astype('f2').astype('f4').reshape(len(i),4,4)
    coeff=a['coef'][i];v=(coeff[...,None]*stored).sum(1)
    x=a['d']['x'][i];high=a['high'][i]
    pre=x+tone*v[:,:3]+structure*v[:,3,None]*high
    out=np.clip(pre,0,1)
    return out,pre,(f,m,c,hf,hm,hc,hb,hd,mw,cw,mix,h,raw,coeff,high)
def backward(p,err,pre,state):
    W,b,U,d,Q,e,A,j,B,k,F,l,H,g=p
    f,m,c,hf,hm,hc,hb,hd,mw,cw,mix,h,raw,coeff,high=state
    err=err*((pre>0)&(pre<1))
    eout=np.concatenate([err,(err*high).sum(1,keepdims=True)],1)
    dr=(eout[:,None,:]*coeff[...,None]).reshape(-1,4)*(np.abs(raw)<LIM)
    dh=(dr@H.T)*(h>0);dm=dh@F.T
    fn=W.shape[1];mn=U.shape[1];cn=Q.shape[1]
    df=dm[:,:fn]*(hf>0);dmid=dm[:,None,fn:fn+mn]*mw*(hm>0)
    ddeep=dm[:,None,fn+mn:]*cw*(hd>0)
    db=(ddeep@B.T)*(hb>0);dc=(ddeep+db@A.T)*(hc>0)
    return [f.T@df,df.sum(0),m.reshape(-1,m.shape[-1]).T@dmid.reshape(-1,mn),dmid.sum((0,1)),
            c.reshape(-1,c.shape[-1]).T@dc.reshape(-1,cn),dc.sum((0,1)),
            hc.reshape(-1,cn).T@db.reshape(-1,db.shape[-1]),db.sum((0,1)),
            hb.reshape(-1,hb.shape[-1]).T@ddeep.reshape(-1,cn),ddeep.sum((0,1)),
            mix.T@dh,dh.sum(0),h.T@dr,dr.sum(0)]
def lossgrad(a,i,out):
    d=a['d'];x=d['x'][i];y=d['y'][i];err=out-y;ref=np.abs(x-y)
    bg=~d['mask'][i];critical=np.isin(d['idx'][i],[1,4,5,7,8])
    wt=np.where(bg,6.,np.where(critical,2.,1.)).astype('f4')[:,None]
    excess=np.maximum(np.abs(err)-ref-.0005,0)
    preserve=np.where(ref<.008,wt*3.,0)+np.where(bg[:,None],10.,0.)
    return (2*(wt*err+5*wt*excess*np.sign(err)+preserve*(out-x))/err.size).astype('f4')
def fit(items,spec,geo,seed,steps):
    p=init(spec,geo,seed);r=np.random.default_rng(seed+100)
    mom=[np.zeros_like(v) for v in p];var=[np.zeros_like(v) for v in p]
    shifts=((0,1),(1,0),(1,1),(2,1))
    data=[(prepare(d,geo),[(dy,dx,prepare(shift(d,dy,dx),geo)) for dy,dx in shifts]) for d in items]
    for step in range(1,steps+1):
        a,views=data[r.integers(len(data))];dy,dx,b=views[r.integers(len(views))]
        pools=a['full_pools'];i=np.concatenate([r.choice(pool,16) for pool in pools]);_,w=V['shape'](a['d']);j=i+dy*w+dx
        x=a['d']['x'][i];xx=b['d']['x'][j];np.testing.assert_array_equal(x,xx)
        o,pre,s=forward(a,p,i);ob,preb,sb=forward(b,p,j)
        phase=5*((o-x)-(ob-xx))/o.size
        ga=backward(p,lossgrad(a,i,o)+phase,pre,s);gb=backward(p,lossgrad(b,j,ob)-phase,preb,sb)
        for v,m,q,g,h in zip(p,mom,var,ga,gb):
            z=(g+h)*.5;m*=.9;m+=.1*z;q*=.999;q+=.001*z*z
            v-=.00065*(m/(1-.9**step))/(np.sqrt(q/(1-.999**step))+1e-8)
    return p
def predict(a,p,tone=1.,structure=1.):
    x=a['d']['x'];result=np.empty_like(x)
    for start in range(0,len(x),1024):
        i=np.arange(start,min(start+1024,len(x)));result[i]=forward(a,p,i,tone,structure)[0]
    assert np.isfinite(result).all()
    return result
def regions(d,out):
    x,y=d['x'],d['y'];h,w=V['shape'](d);m=d['mask'];idx=d['idx']
    rs={n:m&(idx==i) for i,n in enumerate(NAMES,1)}
    rs.update(foreground=m,background=~m);ret={}
    for n,r in rs.items():
        if not r.any():continue
        row=dict(pixels=int(r.sum()),identity_mae=float(np.abs(x[r]-y[r]).mean()),model_mae=float(np.abs(out[r]-y[r]).mean()),edit_rms=float(np.sqrt(np.mean((out[r]-x[r])**2))))
        rr=r.reshape(h,w);edge=rr[:,:-1]&rr[:,1:]
        if edge.any():
            dx,dy,dp=[np.diff(v.reshape(h,w,3),axis=1) for v in (x,y,out)]
            row.update(identity_detail_mae=float(np.abs(dx[edge]-dy[edge]).mean()),model_detail_mae=float(np.abs(dp[edge]-dy[edge]).mean()))
        ret[n]=row
    return ret
def assess(d,p,geo,baseline=False,controls=False):
    a=R['prepare'](d,True) if baseline else prepare(d,geo)
    fn=R['predict'] if baseline else predict
    out=fn(a,p);rows=regions(d,out);h,w=V['shape'](d)
    orig=(out-d['x']).reshape(h,w,3);phase=[]
    for dy,dx in ((0,1),(1,0),(1,1),(2,2),(3,3)):
        moved=shift(d,dy,dx)
        b=R['prepare'](moved,True) if baseline else prepare(moved,geo)
        correction=(fn(b,p)-moved['x']).reshape(h,w,3)
        e=np.abs(correction[24+dy:h-24+dy,24+dx:w-24+dx]-orig[24:h-24,24:w-24])
        phase.append((float(e.mean()),float(np.quantile(e,.99))))
    result={'regions':rows,'phase':{'mean':float(np.mean([v[0] for v in phase])),'worst_p99':max(v[1] for v in phase)}}
    if not baseline and controls:
        np.testing.assert_array_equal(predict(a,p,0.,0.),d['x'])
        # Controls are independent bounded composition scales, not vendor controls.
        tone=predict(a,p,1.,0.);detail=predict(a,p,0.,1.)
        result['controls']={'zero_exact':True,'tone_rms':float(np.sqrt(np.mean((tone-d['x'])**2))),'structure_rms':float(np.sqrt(np.mean((detail-d['x'])**2)))}
    return result,out
def score(m):
    return R['score'](m)+10*max(0,m['regions'].get('skin_proxy',{}).get('model_mae',0)-m['regions'].get('skin_proxy',{}).get('identity_mae',0))
def pack(p,spec,geo,seed):
    f,m,c,b,z=spec;n=72 if geo else 27
    flat=np.concatenate([v.ravel() for v in p]).astype('<f4')
    mac=n*f+(n*m)/4+(n*c+c*b+b*c)/16+(f+m+c)*z+z*4
    return {'architecture':'three-scale residual bottleneck and skip fusion, tone/structure','spec':list(spec),'geometry_required':geo,'parameter_shapes':[list(v.shape) for v in p],'parameters':len(flat),'weights':flat.tolist(),'sha256':hashlib.sha256(flat.tobytes()).hexdigest(),'nominal_mac_per_low_pixel':mac,'seed':seed,'runtime_approved':False}
def unpack(pkg):
    w=np.asarray(pkg['weights'],'<f4');assert hashlib.sha256(w.tobytes()).hexdigest()==pkg['sha256']
    sizes=[int(np.prod(s)) for s in pkg['parameter_shapes']];assert sum(sizes)==len(w)
    return [v.reshape(s) for v,s in zip(np.split(w,np.cumsum(sizes)[:-1]),pkg['parameter_shapes'])]
def baseline(path):
    with zipfile.ZipFile(path) as z:
        hits=[n for n in z.namelist() if n.endswith('rgb_texture_guard.json')];assert len(hits)==1
        m=json.loads(z.read(hits[0]))
    assert m['sha256']=='639ca9b26261cfb9b8f6e24f9f4154f39490c93ef364b81ace1df2ac5088e5ca'
    return V['unpack'](m)
def train(dev,environment,head,seen,root,out,steps):
    old=archive(dev)+archive(environment);heads=archive(head);known=archive(seen)
    data=[d for d in old if d['meta']['split']=='train']+heads[:3]+new_scenes(root/'train','train')
    val=[d for d in old if d['meta']['split']=='validation']+heads[3:]+known+new_scenes(root/'validation','validation')
    hashes=[d['meta']['source']['scene_sha256'] for d in data+val];assert len(set(hashes))==len(hashes)
    out.mkdir(parents=True,exist_ok=False);r={'train':[d['name'] for d in data],'validation':[d['name'] for d in val],'seen_hashes':hashes,'models':{},'runtime_approved':False,'target':'Blender light transport, not NVIDIA output'}
    for n,spec in SPECS.items():
        geo=n=='geometry_guided';p=fit(data,spec,geo,7401,steps)
        rows=[assess(d,p,geo)[0] for d in val];loss=float(np.mean([score(m) for m in rows]));pkg=pack(p,spec,geo,7401)
        (out/(n+'.json')).write_text(json.dumps(pkg,indent=2,allow_nan=False))
        r['models'][n]={'score':loss,'sha256':pkg['sha256'],'parameters':pkg['parameters'],'nominal_mac_per_low_pixel':pkg['nominal_mac_per_low_pixel'],'validation':rows}
        print('nr_pyramid_validation',n,loss,flush=True)
    r['selected_rgb']=min((n for n in SPECS if n!='geometry_guided'),key=lambda n:r['models'][n]['score'])
    (out/'training-report.json').write_text(json.dumps(r,indent=2,allow_nan=False))
def test(frozen,base,root,out):
    r=json.loads((frozen/'training-report.json').read_text());data=new_scenes(root,'test')
    hashes=[d['meta']['source']['scene_sha256'] for d in data];assert not set(hashes)&set(r['seen_hashes'])
    p0=baseline(base);models={'frozen_rgb_texture_guard':(p0,False,True)}
    for n,v in r['models'].items():
        pkg=json.loads((frozen/(n+'.json')).read_text());assert pkg['sha256']==v['sha256'];models[n]=(unpack(pkg),pkg['geometry_required'],False)
    out.mkdir(parents=True,exist_ok=False);report={'selected_rgb':r['selected_rgb'],'models':{n:{k:v[k] for k in ('parameters','nominal_mac_per_low_pixel','sha256')} for n,v in r['models'].items()},'scenes':{},'gates':{},'runtime_approved':False}
    for d in data:
        rows={};imgs=[d['x']];h,w=V['shape'](d)
        for n,(p,geo,base) in models.items():
            rows[n],img=assess(d,p,geo,base,True);imgs.append(img)
        imgs.append(d['y']);report['scenes'][d['name']]=rows
        sheet=Image.fromarray(np.uint8(np.clip(np.concatenate([v.reshape(h,w,3) for v in imgs],1),0,1)*255+.5))
        sheet.save(out/(d['name']+'.png'))
    for n in SPECS:
        checks=[]
        for scene in report['scenes'].values():
            m=scene[n];r=m['regions'];b=scene['frozen_rgb_texture_guard']['regions']
            checks.append(r['foreground']['model_mae']<b['foreground']['model_mae'] and all(r[k]['model_mae']<=r[k]['identity_mae']+.001 for k in ('background','skin_proxy','metal','stone','foliage','water_proxy') if k in r) and m['phase']['mean']<=.003 and m['phase']['worst_p99']<=.025 and r['foreground'].get('model_detail_mae',0)<=r['foreground'].get('identity_detail_mae',0)+.001)
        report['gates'][n]=all(checks)
    report['columns']=['source',*models,'target']
    report['limitations']='Physically rendered synthetic targets, not DLSS reference frames; geometry-guided variant unavailable in current presentation-only host; no GPU timing.'
    (out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print('nr_pyramid_holdout_json='+json.dumps(report,allow_nan=False),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='mode',required=True)
    t=sub.add_parser('train')
    for n in ('dev','environment','head','seen','scenes','out'):t.add_argument(n,type=Path)
    t.add_argument('--steps',type=int,default=3000)
    h=sub.add_parser('test')
    for n in ('frozen','base','scenes','out'):h.add_argument(n,type=Path)
    a=p.parse_args()
    if a.mode=='train':train(a.dev,a.environment,a.head,a.seen,a.scenes,a.out,a.steps)
    else:test(a.frozen,a.base,a.scenes,a.out)
