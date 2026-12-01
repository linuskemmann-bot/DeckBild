"""HDR-only extension of the existing direct linear gain method.
Keep the source-only highlight and black protection, compare quarter and half
resolution, with optional scalar modulation of existing luminance detail.
Ground truth labels only weight the objective and evaluate it.
"""
import argparse,json,hashlib,runpy
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
D=runpy.run_path(str(HERE/'hdr-direct-gain.py'))
P,H=D['P'],D['H']
CAP=.12
LUMA=np.array([.2126,.7152,.0722],'f4')
SPECS={'quarter_gain':(4,False),'half_gain':(2,False),'half_gain_detail':(2,True)}
NAMES=('skin_proxy','fabric','leather','metal','stone','wood','foliage','water_proxy')
def read(root,split):
    items=[]
    for path in sorted(root.glob('*/manifest.json')):
        m=json.loads(path.read_text());assert m['split']==split
        for n in ('input','target'):
            assert hashlib.sha256((path.parent/(n+'.exr')).read_bytes()).hexdigest()==m['files'][n]['sha256']
        x,y=[P['read_exr'](path.parent/(n+'.exr'),'ViewLayer') for n in ('input','target')]
        geom=P['prepare'](x,y,(m['height'],m['width']))
        items.append((path.parent.name,m['scene_sha256'],(x['rgb'],y['rgb'],geom['valid'],geom['object_index'])))
    assert items
    return items
def prepare(pair,exposure,factor):
    x,y,mask,idx=pair
    src=(x*exposure).astype('f4');target=(y*exposure).astype('f4')
    h,w=src.shape[:2];lh,lw=h//factor,w//factor
    valid=np.isfinite(src).all(2)&(src>=0).all(2)&(src<=65504).all(2)
    safe=np.where(valid[...,None],src,0);code=H['code'](safe).astype('f4')
    low=code.reshape(lh,factor,lw,factor,3).mean((1,3)).astype('f2').astype('f4')
    lowvalid=valid.reshape(lh,factor,lw,factor).all((1,3))
    pad=np.pad(low,((1,1),(1,1),(0,0)),mode='edge');vm=np.pad(lowvalid,1,mode='edge')
    features=np.concatenate([pad[j:j+lh,i:i+lw] for j in range(3) for i in range(3)],-1).reshape(-1,27)-.5
    lv=np.logical_and.reduce([vm[j:j+lh,i:i+lw] for j in range(3) for i in range(3)])
    pad=np.pad(code,((1,1),(1,1),(0,0)),mode='edge');vm=np.pad(valid,1,mode='edge')
    edge=np.maximum.reduce([np.max(np.abs(pad[j:j+h,i:i+w]-code),-1) for j in range(3) for i in range(3)])
    near=np.logical_and.reduce([vm[j:j+h,i:i+w] for j in range(3) for i in range(3)])
    peak=safe.max(2);lum=safe@LUMA
    gate=np.clip((.22-edge)/.14,0,1)*np.clip(lum/.025,0,1)*np.clip((12.5-peak)/8.5,0,1)*np.clip((edge-.002)/.018,0,1)*near*(lum>=.002)*(peak<12.5)
    yy,xx=np.indices((h,w),dtype='f4');u=(xx+.5)/factor-.5;v=(yy+.5)/factor-.5
    ix=np.floor(u).astype('i4');iy=np.floor(v).astype('i4');fx=u-ix;fy=v-iy
    ids=[];ws=[];bil=np.zeros_like(code)
    for j in range(2):
      for i in range(2):
        qx=np.clip(ix+i,0,lw-1);qy=np.clip(iy+j,0,lh-1)
        b=(fx if i else 1-fx)*(fy if j else 1-fy);c=low[qy,qx];bil+=b[...,None]*c
        wt=b*np.exp(-np.sum((code-c)**2,-1)/.0128)*lv[qy,qx]
        ids.append((qy*lw+qx).ravel());ws.append(wt.ravel())
    ids=np.stack(ids,1);ws=np.stack(ws,1).astype('f4');total=ws.sum(1)
    ws/=np.maximum(total[:,None],1e-8)
    gate=gate.ravel()*np.clip(total/.25,0,1)*(total>1e-8)
    detail=np.clip((code-bil)@LUMA,-.12,.12).ravel()
    regions={name:(mask&(idx==i)).ravel() for i,name in enumerate(NAMES,1)}
    regions.update(foreground=mask.ravel(),background=(~mask).ravel())
    pools=[np.flatnonzero(r) for n,r in regions.items() if n!='foreground' and r.any()]
    sx=src.reshape(-1,3);ty=target.reshape(-1,3)
    norm=np.maximum(np.maximum(np.abs(sx).max(1),np.abs(ty).max(1)),.1)
    importance=np.where(~mask.ravel(),5.,np.where(np.isin(idx.ravel(),[4,5,7,8]),2.,1.)).astype('f4')
    return dict(src=sx,target=ty,gate=gate,features=features,ids=ids,ws=ws,detail=detail,regions=regions,pools=pools,norm=norm,importance=importance,shape=(h,w))
def init(detail,seed):
    r=np.random.default_rng(seed);n=2 if detail else 1
    return [r.normal(0,.06,(27,12)).astype('f4'),np.zeros(12,'f4'),r.normal(0,.003,(12,n)).astype('f4'),np.zeros(n,'f4')]
def forward(a,p,i):
    W,b,V,c=p;f=a['features'][a['ids'][i]];h=np.maximum(f@W+b,0);z=h@V+c
    lim=np.asarray([CAP]+([.25] if z.shape[-1]==2 else []),'f4')
    stored=np.clip(z,-lim,lim).astype('f2').astype('f4')
    mix=(stored*a['ws'][i,:,None]).sum(1)
    before=mix[:,0]+(mix[:,1]*a['detail'][i] if len(lim)==2 else 0)
    gain=np.clip(before,-CAP,CAP)*a['gate'][i]
    x=a['src'][i];out=x*(1+gain[:,None])
    return out,(f,h,z,lim,before)
def gradient(a,p,i):
    out,(f,h,z,lim,before)=forward(a,p,i)
    x=a['src'][i];y=a['target'][i];norm=a['norm'][i,None]
    err=(out-y)/norm;baseline=np.abs(x-y)/norm
    excess=np.maximum(np.abs(err)-baseline-.002,0.)
    importance=a['importance'][i,None]
    preserve=np.where(baseline<.015,3.,0.)+np.where(a['regions']['background'][i,None],8.,.3)
    der=importance*(err/np.sqrt(err*err+.0004)+4*excess*np.sign(err)+preserve*(out-x)/norm)
    dg=np.mean(der*x/norm,axis=1)*a['gate'][i]*(np.abs(before)<CAP)/len(i)
    e=dg[:,None] if len(lim)==1 else np.stack((dg,dg*a['detail'][i]),1)
    dz=e[:,None,:]*a['ws'][i,:,None]*(np.abs(z)<lim)
    dh=(dz@p[2].T)*(h>0)
    return [f.reshape(-1,27).T@dh.reshape(-1,12),dh.sum((0,1)),h.reshape(-1,12).T@dz.reshape(-1,len(lim)),dz.sum((0,1))]
def fit(items,spec,seed,steps):
    factor,detail=spec;p=init(detail,seed);r=np.random.default_rng(seed+100)
    train=[prepare(pair,e,factor) for pair in items for e in (.5,1.,2.,4.)]
    m=[np.zeros_like(v) for v in p];v=[np.zeros_like(v) for v in p]
    for step in range(1,steps+1):
        a=train[r.integers(len(train))];i=np.concatenate([r.choice(pool,24) for pool in a['pools']])
        for z,mm,vv,g in zip(p,m,v,gradient(a,p,i)):
            mm*=.9;mm+=.1*g;vv*=.999;vv+=.001*g*g
            z-=.00025*(mm/(1-.9**step))/(np.sqrt(vv/(1-.999**step))+1e-8)
    return p
def predict(a,p):
    x=a['src'];out=np.empty_like(x)
    for start in range(0,len(x),8192):
        i=np.arange(start,min(start+8192,len(x)));out[i]=forward(a,p,i)[0]
    assert np.isfinite(out).all()
    np.testing.assert_array_equal(out[a['gate']==0],x[a['gate']==0])
    assert np.all(np.abs(out-x)<=np.abs(x)*(CAP+1e-6)+1e-7)
    np.testing.assert_allclose(out[:,0]*x[:,1],out[:,1]*x[:,0],rtol=2e-6,atol=2e-6)
    return out
def metrics(a,p):
    x,y=a['src'],a['target'];out=predict(a,p);n=a['norm'][:,None]
    return {k:{'identity':float(np.mean(np.abs(x[r]-y[r])/n[r])),'model':float(np.mean(np.abs(out[r]-y[r])/n[r])),'change':float(np.mean(np.abs(out[r]-x[r])/n[r]))} for k,r in a['regions'].items() if r.any()},out
def phase(pair,p,factor):
    x,y,m,i=pair;h,w=x.shape[:2];a=prepare(pair,2.,factor)
    base=((predict(a,p)-a['src'])/np.maximum(np.abs(a['src']).max(1,keepdims=True),.1)).reshape(h,w,3)
    values=[]
    for dy,dx in ((0,1),(1,0),(1,1),(2,2),(3,3)):
        shift=lambda z:np.roll(z,(dy,dx),(0,1))
        b=prepare(tuple(shift(z) for z in pair),2.,factor)
        r=((predict(b,p)-b['src'])/np.maximum(np.abs(b['src']).max(1,keepdims=True),.1)).reshape(h,w,3)
        e=np.abs(r[24+dy:h-24+dy,24+dx:w-24+dx]-base[24:h-24,24:w-24])
        values.append([float(e.mean()),float(np.quantile(e,.99))])
    return {'mean':float(np.mean([x[0] for x in values])),'p99':max(x[1] for x in values)}
def evaluate(items,p,factor):
    return [{'scene':name,'exposures':[metrics(prepare(pair,e,factor),p)[0] for e in (.5,1.,2.,4.)],'phase':phase(pair,p,factor)} for name,_,pair in items]
def score(rows):
    vals=[]
    for row in rows:
        for r in row['exposures']:
            f=r['foreground'];bg=r.get('background',{})
            vals.append(f['model']/max(f['identity'],1e-7)+80*max(0,bg.get('model',0)-bg.get('identity',0)-.001)+sum(40*max(0,r[k]['model']-r[k]['identity']-.001) for k in ('metal','stone','foliage','water_proxy') if k in r))
    return float(np.mean(vals)+np.mean([2*r['phase']['p99'] for r in rows]))
def pack(p,spec,seed):
    w=np.concatenate([v.ravel() for v in p]).astype('<f4')
    return dict(factor=spec[0],outputs=2 if spec[1] else 1,parameters=len(w),weights=w.tolist(),sha256=hashlib.sha256(w.tobytes()).hexdigest(),cap=CAP,seed=seed,encoding='linear_scRGB',runtime_approved=False)
def unpack(pkg):
    w=np.asarray(pkg['weights'],'<f4');n=pkg['outputs']
    assert hashlib.sha256(w.tobytes()).hexdigest()==pkg['sha256'] and len(w)==336+13*n
    return [w[:324].reshape(27,12),w[324:336],w[336:336+12*n].reshape(12,n),w[336+12*n:]]
def train(old,root,out):
    base=D['pairs'](old,'hdr-material',(1621,1747,1867))
    dev=read(root/'train','train');val=read(root/'validation','validation')
    items=base[:2]+[x[2] for x in dev]
    validation=[('known-1867','known',base[2])]+val
    out.mkdir(parents=True,exist_ok=False);report={'seen_hashes':[x[1] for x in dev+val],'models':{},'runtime_approved':False}
    for name,spec in SPECS.items():
        p=fit(items,spec,6201,4500);rows=evaluate(validation,p,spec[0]);loss=score(rows);pkg=pack(p,spec,6201)
        (out/(name+'.json')).write_text(json.dumps(pkg,indent=2,allow_nan=False))
        report['models'][name]={'score':loss,'sha256':pkg['sha256'],'validation':rows}
        print('hdr_environment_validation',name,loss,flush=True)
    report['selected']=min(report['models'],key=lambda n:report['models'][n]['score'])
    (out/'training-report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
def test(frozen,root,out):
    train=json.loads((frozen/'training-report.json').read_text());items=read(root,'test')
    assert not set(x[1] for x in items)&set(train['seen_hashes'])
    assert len(set(x[1] for x in items))==len(items)
    out.mkdir(parents=True,exist_ok=False);r={'selected':train['selected'],'models':{},'runtime_approved':False,'encoding':'linear scRGB test, not HDR display'}
    for n,v in train['models'].items():
        pkg=json.loads((frozen/(n+'.json')).read_text());assert pkg['sha256']==v['sha256'];p=unpack(pkg)
        rows=evaluate(items,p,pkg['factor'])
        gate=all(row['phase']['mean']<=.003 and row['phase']['p99']<=.025 and all(e['foreground']['model']<e['foreground']['identity'] and all(e[k]['model']<=e[k]['identity']+.001 for k in ('background','metal','stone','foliage','water_proxy') if k in e) for e in row['exposures']) for row in rows)
        r['models'][n]={'gate':gate,'rows':rows,'parameters':pkg['parameters'],'sha256':pkg['sha256']}
        for name,_,pair in items:
            a=prepare(pair,2.,pkg['factor']);h,w=a['shape'];pred=predict(a,p)
            sheet=np.concatenate([H['code'](x.reshape(h,w,3)) for x in (a['src'],pred,a['target'])],1)
            Image.fromarray(np.uint8(np.clip(sheet,0,1)*255+.5)).save(out/(name+'-'+n+'.png'))
    (out/'report.json').write_text(json.dumps(r,indent=2,allow_nan=False))
    print('hdr_environment_holdout_json='+json.dumps(r,allow_nan=False),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='mode',required=True)
    t=sub.add_parser('train')
    for n in ('old','scenes','out'):t.add_argument(n,type=Path)
    h=sub.add_parser('test')
    for n in ('frozen','scenes','out'):h.add_argument(n,type=Path)
    a=p.parse_args()
    if a.mode=='train':train(a.old,a.scenes,a.out)
    else:test(a.frozen,a.scenes,a.out)
