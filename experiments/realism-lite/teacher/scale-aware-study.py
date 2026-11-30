"""Development ablation of scale-aware residual models; evaluation assets previously seen."""
import argparse,json,zipfile,runpy
from pathlib import Path
import numpy as np
from PIL import Image

def area(a,f):
 h,w=a.shape[:2]; assert h%f==w%f==0
 return a.reshape(h//f,f,w//f,f,*a.shape[2:]).mean((1,3)).astype('f4')
def patch(a,d):
 h,w=a.shape[:2]; p=np.pad(a,((d,d),(d,d),(0,0)),mode='edge')
 return np.concatenate([p[j*d:j*d+h,i*d:i*d+w] for j in range(3) for i in range(3)],-1).reshape(-1,27)-.5
def prepare(d,f):
 h,w=d['meta']['source']['height'],d['meta']['source']['width']; x=d['x'].reshape(h,w,3); y=d['y'].reshape(h,w,3); m=d['mask'].reshape(h,w); idx=d['idx'].reshape(h,w)
 low=area(x,f); target=area(y-x,f).reshape(-1,3); coverage=area(m,f).ravel()
 regions=[area(m&(idx==i),f).ravel()>.75 for i in range(1,6)] if d['family']=='material' else [coverage>.75]; regions.append(coverage<.01); pools=[np.flatnonzero(r) for r in regions if r.any()]
 a=patch(low,1); return dict(d=d,factor=f,low=low,target=target,coverage=coverage,pools=pools,local=a,multi=np.concatenate([a,patch(low,3)],-1))
def fit(train,mode,width,seed,steps):
 rng=np.random.default_rng(seed); dim=27 if mode=='local' else 54; w=rng.normal(0,.08,(dim,width)).astype('f4'); b=np.zeros(width,'f4'); v=rng.normal(0,.04,(width,3)).astype('f4'); c=np.zeros(3,'f4'); params=[w,b,v,c]; mom=[np.zeros_like(p) for p in params]; var=[np.zeros_like(p) for p in params]
 families={k:[a for a in train if a['d']['family']==k] for k in ('head','material')}
 for t in range(1,steps+1):
  ds=list(families.values())[rng.integers(2)]; a=ds[rng.integers(len(ds))]; pools=a['pools']; i=np.concatenate([rng.choice(p,max(1,128//len(pools))) for p in pools]); f=a[mode][i]; target=a['target'][i]; h=np.maximum(f@w+b,0); o=h@v+c
  penalty=np.where(np.max(np.abs(target),axis=1,keepdims=True)<.005,2.,0.)*np.where(a['coverage'][i,None]>.75,1.,2.)
  e=(2*((o-target)+penalty*o)/o.size).astype('f4'); dh=(e@v.T)*(h>0); grads=[f.T@dh,dh.sum(0),h.T@e,e.sum(0)]
  for p,m,q,g in zip(params,mom,var,grads):
   m*=.9;m+=.1*g;q*=.999;q+=.001*g*g;p-=.0015*(m/(1-.9**t))/(np.sqrt(q/(1-.999**t))+1e-8)
 return params
def reconstruct(a,params,mode):
 d=a['d']; h,w=d['meta']['source']['height'],d['meta']['source']['width']; x=d['x'].reshape(h,w,3); m=d['mask'].reshape(h,w); low=a['low']; lh,lw=low.shape[:2]; W,b,V,c=params
 r=np.clip(np.maximum(a[mode]@W+b,0)@V+c,-.15,.15).reshape(lh,lw,3).astype('f2').astype('f4');low=low.astype('f2').astype('f4')
 yy,xx=np.indices((h,w),dtype='f4'); ux=(xx+.5)*lw/w-.5;uy=(yy+.5)*lh/h-.5;ix=np.floor(ux).astype(int);iy=np.floor(uy).astype(int);fx=ux-ix;fy=uy-iy
 total=np.zeros((h,w),'f4');rs=np.zeros_like(x);bil=np.zeros_like(x);bilcolor=np.zeros_like(x)
 for j in range(2):
  for i in range(2):
   qx=np.clip(ix+i,0,lw-1);qy=np.clip(iy+j,0,lh-1);rr=r[qy,qx];cc=low[qy,qx];ww=(fx if i else 1-fx)*(fy if j else 1-fy);bil+=ww[...,None]*rr;bilcolor+=ww[...,None]*cc;weight=ww*np.exp(-np.sum((x-cc)**2,axis=-1)/.0128);total+=weight;rs+=weight[...,None]*rr
 pad=np.pad(m,1,mode='edge');n=sum(pad[j:j+h,i:i+w].astype('f4') for j in range(3) for i in range(3));gate=m*np.clip((n-4)/5,0,1);fast=(n==9)&(np.sum((x-bilcolor)**2,axis=-1)<=.0025)
 guided=rs/np.maximum(total[...,None],1e-8)*np.clip(total[...,None]/.25,0,1)*gate[...,None];delta=np.where(fast[...,None],bil,guided);out=np.clip(x+delta,0,1);np.testing.assert_array_equal(out[~m],x[~m]);return out.reshape(-1,3)
def metrics(data,params,mode):
 out={}
 for a in data:
  d=a['d'];p=reconstruct(a,params,mode);m=d['mask'];idx=d['idx'];regions={'head':m} if d['family']=='head' else {k:m&(idx==i) for i,k in enumerate(['skin_proxy','fabric','leather','metal','floor'],1)};regions['background']=~m
  for name,r in regions.items():
   if not r.any():continue
   z=out.setdefault(name,[0,0.,0.]);z[0]+=int(r.sum());z[1]+=float(np.abs(d['x'][r]-d['y'][r]).sum()/3);z[2]+=float(np.abs(p[r]-d['y'][r]).sum()/3)
 return {k:{'pixels':n,'identity':a/n,'model':b/n} for k,(n,a,b) in out.items()}
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('materials',type=Path);p.add_argument('heads',type=Path);p.add_argument('pbr',type=Path);p.add_argument('independent',type=Path);p.add_argument('output',type=Path);p.add_argument('--base',type=Path,default=Path(__file__).with_name('mixed-appearance-study.py'));a=p.parse_args();load=runpy.run_path(str(a.base))['load']
 def read(path,names,fam):
  with zipfile.ZipFile(path) as z:return [load(z,n,fam) for n in names]
 m=read(a.materials,[f'material-{i}' for i in (11,22,33)],'material');h=read(a.heads,[f'view-{i}' for i in range(4)],'head');t=read(a.pbr,[f'pbr-{i}' for i in (66,77)],'material');u=read(a.independent,[f'renders/view-{i}' for i in range(4)],'head');train=m[:2]+h[:3];assert all(d['meta']['split']=='train' for d in train);assert all(d['meta']['split']=='test' for d in t+u)
 training=[prepare(d,f) for d in train for f in (1,2,4)];groups={f'{name}_{f}x':[prepare(d,f) for d in ds] for name,ds in [('validation',m[2:]+h[3:]),('pbr',t),('independent',u)] for f in (2,4)}
 variants={'rgb12':('local',12),'rgb24':('local',24),'multiscale16':('multi',16)};result={}
 for name,(mode,width) in variants.items():
  runs=[];dim=27 if mode=='local' else 54
  for seed in (2027,2028,2029):
   params=fit(training,mode,width,seed,4000);runs.append({'seed':seed,'groups':{k:metrics(v,params,mode) for k,v in groups.items()}})
   if seed==2027:
    for key in ('pbr_4x','independent_4x'):
     item=groups[key][0];d=item['d'];hh,ww=d['meta']['source']['height'],d['meta']['source']['width'];sheet=np.concatenate([v.reshape(hh,ww,3) for v in (d['x'],reconstruct(item,params,mode),d['y'])],1);Image.fromarray(np.uint8(sheet*255+.5)).save(a.output.parent/f'{name}-{key}.png')
  result[name]={'parameters':dim*width+width+width*3+3,'macs':dim*width+width*3,'runs':runs,'mean':{g:{k:{'identity':runs[0]['groups'][g][k]['identity'],'model':float(np.mean([r['groups'][g][k]['model'] for r in runs]))} for k in runs[0]['groups'][g]} for g in groups}}
  print(name,json.dumps(result[name]['mean']),flush=True)
 a.output.write_text(json.dumps({'development_only':True,'steps_per_run':4000,'train_factors':[1,2,4],'variants':result,'limitations':'Previously seen assets; spatial CPU simulation, no temporal stage, privileged geometry taper, no hardware timing or runtime weights.'},indent=2,allow_nan=False)+'\n')
if __name__=='__main__':main()
