"""HDR linear-light quality study of the frozen SDR robust candidate.
Uses original scene-linear EXR renders, not synthetic expansion of SDR.
Blender values are not calibrated display luminance: exposures are controlled
stress cases, with scRGB scale 1=80 nits. No hardware/display or PQ claim.
"""
import argparse,json,hashlib,zipfile,runpy
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
P=runpy.run_path(str(HERE/'prepare_tensors.py'))
LUMA=np.array([.2126,.7152,.0722],dtype='f4')
def clip(x):return np.clip(x,0,1)
def enc(x):return np.where(x<=.0031308,12.92*x,1.055*np.maximum(x,0)**(1/2.4)-.055)
def dec(x):return np.where(x<=.04045,x/12.92,((np.maximum(x,0)+.055)/1.055)**2.4)
def code(x):
    return enc(np.maximum(x,0)/(1+np.maximum(x.max(2,keepdims=True),0))).astype('f4')
def render(x,w,cap):
    h,ww=x.shape[:2];assert h%4==0 and ww%4==0
    valid=np.isfinite(x).all(2)&(x>=0).all(2)&(x<=65504).all(2)
    safe=np.where(valid[...,None],x,0)
    mapped=code(safe)
    lh,lw=h//4,ww//4
    low=mapped.reshape(lh,4,lw,4,3).mean((1,3)).astype('f2').astype('f4')
    low_valid=valid.reshape(lh,4,lw,4).all((1,3))
    pad=np.pad(low,((1,1),(1,1),(0,0)),mode='edge')
    vm=np.pad(low_valid,1,mode='edge')
    features=np.concatenate([pad[j:j+lh,i:i+lw] for j in range(3) for i in range(3)],-1).reshape(-1,27)-.5
    raw=np.clip(np.maximum(features@w[:324].reshape(12,27).T+w[324:336],0)@w[336:372].reshape(3,12).T+w[372:375],-.15,.15)
    raw=raw.reshape(lh,lw,3).astype('f2').astype('f4')
    raw_valid=np.logical_and.reduce([vm[j:j+lh,i:i+lw] for j in range(3) for i in range(3)])
    pad=np.pad(mapped,((1,1),(1,1),(0,0)),mode='edge');vm=np.pad(valid,1,mode='edge')
    edge=np.maximum.reduce([np.max(np.abs(pad[j:j+h,i:i+ww]-mapped),-1) for j in range(3) for i in range(3)])
    near_valid=np.logical_and.reduce([vm[j:j+h,i:i+ww] for j in range(3) for i in range(3)])
    old=dec(mapped)@LUMA;peak=safe.max(2)
    gate=clip((.18-edge)/.12)*clip(old/.025)*clip((12.5-peak)/8.5)
    gate*=near_valid&(old>=.002)&(peak<12.5)
    yy,xx=np.indices((h,ww),dtype='f4');u=(xx+.5)*lw/ww-.5;v=(yy+.5)*lh/h-.5
    ix=np.floor(u).astype(int);iy=np.floor(v).astype(int);fx=u-ix;fy=v-iy
    total=np.zeros((h,ww),'f4');acc=np.zeros_like(mapped)
    for j in range(2):
      for i in range(2):
        qx=np.clip(ix+i,0,lw-1);qy=np.clip(iy+j,0,lh-1)
        k=(fx if i else 1-fx)*(fy if j else 1-fy)
        weight=k*np.exp(-np.sum((mapped-low[qy,qx])**2,-1)/.0128)*raw_valid[qy,qx]
        total+=weight;acc+=weight[...,None]*raw[qy,qx]
    next=dec(clip(mapped+acc/np.maximum(total[...,None],1e-8)))@LUMA
    gain=1+np.clip(next/np.maximum(old,.002)-1,-cap,cap)*gate*clip(total/.25)
    gain=np.where(total>1e-8,gain,1.)
    out=np.where((gain==1)[...,None],x,x*gain[...,None])
    assert np.max(np.abs(gain-1))<=cap+1e-6
    np.testing.assert_array_equal(out[(peak>=12.5)|(~near_valid)|(old<.002)],x[(peak>=12.5)|(~near_valid)|(old<.002)])
    return out,gain

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('candidate','renders','output'):p.add_argument(n,type=Path)
    a=p.parse_args();a.output.mkdir(exist_ok=True,parents=True)
    name='robust_0.08_5_2029'
    with zipfile.ZipFile(a.candidate) as z:
      names=[n for n in z.namelist() if n==name+'.json' or n.endswith('/'+name+'.json')]
      assert len(names)==1
      model=json.loads(z.read(names[0]))
    w=np.asarray(model['weights'],dtype='<f4')
    assert w.shape==(375,) and hashlib.sha256(w.tobytes()).hexdigest()=='f41b3110298b66e5804bedc48421c6847d13d806f0052c830b7d7a7e2275f8e7'
    sums={};cases=[]
    for seed in (1621,1747,1867):
      root=a.renders/f'hdr-material-{seed}'
      manifest=json.loads((root/'manifest.json').read_text())
      assert manifest['split']=='test'
      for n in ('input','target'):
        path=root/manifest['files'][n]['file']
        with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==manifest['files'][n]['sha256']
      x=P['read_exr'](root/'input.exr','ViewLayer');y=P['read_exr'](root/'target.exr','ViewLayer')
      shape=(manifest['height'],manifest['width'])
      check=P['prepare'](x,y,shape)
      mask=check['valid'];idx=check['object_index']
      regions={k:mask&(idx==i) for i,k in enumerate(['skin_proxy','fabric','leather','metal','floor'],1)}
      regions['background']=~mask
      for exposure in (.5,1.,2.,4.):
        src=x['rgb']*exposure;target=y['rgb']*exposure
        assert np.isfinite(src).all() and np.isfinite(target).all()
        variants={'identity':src}
        for cap in (.04,.08):
          out,gain=render(src,w,cap);assert np.isfinite(out).all()
          variants[f'cap_{cap:.2f}']=out
        sheet=np.concatenate([code(src),code(variants['cap_0.04']),code(variants['cap_0.08']),code(target)],1)
        Image.fromarray(np.uint8(clip(sheet)*255+.5)).save(a.output/f'comparison-{seed}-{exposure}.png')
        case={}
        for region,r in regions.items():
          assert r.any()
          # Measure error in linear light (not screenshot RGB), with pooled
          # mean absolute values. Per-exposure ratios prevent bright cases
          # dominating the summary.
          q={n:float(np.abs(v[r]-target[r]).mean()) for n,v in variants.items()}
          case[region]=q
          for n,v in variants.items():
            ratio=q[n]/max(q['identity'],1e-8)
            sums.setdefault(region,{}).setdefault(n,[]).append(ratio)
        cases.append({'seed':seed,'exposure':exposure,'regions':case})
    summary={r:{n:float(np.mean(v)) for n,v in items.items()} for r,items in sums.items()}
    decisions={}
    for n in ('cap_0.04','cap_0.08'):
      mean=float(np.mean([1-summary[r][n] for r in ['skin_proxy','fabric','leather','floor']]))
      worst=max(c['regions'][r][n]/max(c['regions'][r]['identity'],1e-8)-1 for c in cases for r in ('skin_proxy','fabric','leather','metal','floor'))
      decisions[n]={'mean_material_improvement':mean,'worst_region_regression':float(worst),
       'floor_metal_no_regression':all(summary[r][n]<=1.02 for r in ('floor','metal')),
       'development_gate':bool(mean>=.05 and worst<=.15 and all(summary[r][n]<=1.02 for r in ('floor','metal')))}
    report={'model_sha256':model['sha256'],'cases':cases,'mean_relative_linear_error':summary,'decisions':decisions,
      'limitations':'CPU approximation of scRGB shader on linear Blender references at arbitrary exposures; no calibrated HDR display, PQ, real game or temporal validation. Candidate failed earlier SDR holdout. No runtime promotion.'}
    (a.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
