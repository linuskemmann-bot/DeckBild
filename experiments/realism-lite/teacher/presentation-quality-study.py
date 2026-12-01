"""Development quality comparison of the actual SDR presentation path.
No privileged geometry at inference. Reference masks used ONLY for reporting.
No runtime promotion: previously seen assets, not a blind quality proof.
"""
import argparse,json,zipfile,runpy
from pathlib import Path
import numpy as np
from PIL import Image

HERE=Path(__file__).parent
LUMA=np.array([.2126,.7152,.0722],dtype='f4')
VARIANTS={'current_4pct':(.04,1.,0.),'neural_8pct':(.08,1.8,0.),
          'neural_12pct':(.12,2.5,0.),'guarded_detail_8pct':(.08,1.8,.12)}
def clip(x):return np.clip(x,0,1)
def render(x,w):
    h,ww=x.shape[:2];assert h%4==0 and ww%4==0
    low=x.reshape(h//4,4,ww//4,4,3).mean((1,3)).astype('f2').astype('f4')
    lh,lw=low.shape[:2]
    pad=np.pad(low,((1,1),(1,1),(0,0)),mode='edge')
    patches=np.concatenate([pad[j:j+lh,i:i+lw] for j in range(3) for i in range(3)],-1).reshape(-1,27)-.5
    raw=np.clip(np.maximum(patches@w[:324].reshape(12,27).T+w[324:336],0)@w[336:372].reshape(3,12).T+w[372:375],-.15,.15)
    raw=raw.reshape(lh,lw,3).astype('f2').astype('f4')
    p=np.pad(x,((1,1),(1,1),(0,0)),mode='edge')
    edge=np.maximum.reduce([np.max(np.abs(p[j:j+h,i:i+ww]-x),-1) for j in range(3) for i in range(3)])
    y=x@LUMA
    gate=clip((.18-edge)/.12)*clip((y-.015)/.06)*clip((.98-y)/.08)
    yy,xx=np.indices((h,ww),dtype='f4')
    u=(xx+.5)*lw/ww-.5;v=(yy+.5)*lh/h-.5
    ix=np.floor(u).astype(int);iy=np.floor(v).astype(int);fx=u-ix;fy=v-iy
    total=np.zeros((h,ww),'f4');acc=np.zeros_like(x);base=np.zeros_like(x)
    for j in range(2):
      for i in range(2):
        qx=np.clip(ix+i,0,lw-1);qy=np.clip(iy+j,0,lh-1)
        color=low[qy,qx];r=raw[qy,qx]
        k=(fx if i else 1-fx)*(fy if j else 1-fy)
        base+=k[...,None]*color
        weight=k*np.exp(-np.sum((x-color)**2,-1)/.0128)
        total+=weight;acc+=weight[...,None]*r
    proposal=(acc@LUMA)/np.maximum(total,1e-8)/np.maximum(y,.015)
    results={'identity':x}
    for name,(cap,boost,detail) in VARIANTS.items():
        # Detail is a local luminance-only residual, NOT a material classifier.
        # Avoid strongly contrasting pixels; keep the original RGB ratios.
        extra=detail*(y-base@LUMA)/np.maximum(y,.06)*clip((.10-edge)/.07)
        gain=1+np.clip(boost*proposal+extra,-cap,cap)*gate*clip(total/.25)
        gain=np.minimum(gain,1/np.maximum(np.max(x,-1),.0001))
        out=x*gain[...,None]
        np.testing.assert_array_equal(out[gate==0],x[gate==0])
        assert np.isfinite(out).all() and out.min()>=0 and out.max()<=1.000001
        assert np.max(np.abs(gain-1))<=cap+1e-6
        results[name]=out
    return results

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('pbr','independent','output'):p.add_argument(name,type=Path)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    load=runpy.run_path(str(HERE/'mixed-appearance-study.py'))['load']
    w=np.asarray(json.loads((HERE/'student-v054.json').read_text())['weights'],dtype='f4')
    assert w.shape==(375,)
    groups=[]
    for path,names,fam in [(a.pbr,['pbr-66','pbr-77'],'material'),(a.independent,[f'renders/view-{i}' for i in range(4)],'head')]:
      with zipfile.ZipFile(path) as z:
        for name in names:groups.append(load(z,name,fam))
    sums={};cases=[]
    for i,d in enumerate(groups):
      assert d['meta']['split']=='test'
      h,ww=d['meta']['source']['height'],d['meta']['source']['width']
      x=d['x'].reshape(h,ww,3);target=d['y'].reshape(h,ww,3)
      m=d['mask'];idx=d['idx']
      regions={'head':m} if d['family']=='head' else {k:m&(idx==j) for j,k in enumerate(['skin_proxy','fabric','leather','metal','floor'],1)}
      regions['background']=~m
      out=render(x,w)
      row=[x]+[out[n] for n in VARIANTS]+[target]
      Image.fromarray(np.uint8(clip(np.concatenate(row,1))*255+.5)).save(a.output/f'comparison-{i}.png')
      for region,mask in regions.items():
        if not mask.any():continue
        s=sums.setdefault(region,{'pixels':0,'mae':{k:0. for k in out},'changed':{k:0. for k in out}})
        s['pixels']+=int(mask.sum())
        for name,v in out.items():
          vv=v.reshape(-1,3)[mask];tt=target.reshape(-1,3)[mask];xx=x.reshape(-1,3)[mask]
          s['mae'][name]+=float(np.abs(vv-tt).sum()/3)
          s['changed'][name]+=float(np.abs(vv-xx).sum()/3)
      cases.append(d['name'])
    for s in sums.values():
      for k in ('mae','changed'):
        for name in s[k]:s[k][name]/=s['pixels']
    # Predeclared development gate: not a release approval, and no selection
    # if gains are only obtained by sacrificing metal or independent heads.
    decision={}
    for name in VARIANTS:
      critical=['metal','head'];others=['skin_proxy','fabric','leather','floor']
      assert all(r in sums for r in critical+others+['background'])
      decision[name]={
        'critical_no_material_regression':all(sums[r]['mae'][name]<=sums[r]['mae']['identity']+0.001 for r in critical),
        'mean_material_improvement':float(np.mean([1-sums[r]['mae'][name]/max(sums[r]['mae']['identity'],1e-8) for r in others])),
        'background_mean_change':sums['background']['changed'][name]}
      q=decision[name];q['development_gate']=bool(q['critical_no_material_regression'] and q['mean_material_improvement']>=.05 and q['background_mean_change']<=.003)
    report={'development_only':True,'shader_cpu_approximation':'SDR presentation; floating-point order may differ from GPU','cases':cases,
      'comparison_columns':['original',*VARIANTS,'reference_target'],'regions':sums,'variants':decision,
      'limitations':'Previously seen assets; no independent blind evidence, HDR, temporal, real game or hardware test. No geometry input or material identification at inference. No runtime promotion.'}
    (a.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
