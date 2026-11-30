"""Development-only RGB residual limiter; no material labels at inference."""
import argparse,json,runpy,zipfile
from pathlib import Path
import numpy as np
from PIL import Image

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('materials',type=Path);p.add_argument('heads',type=Path);p.add_argument('pbr',type=Path);p.add_argument('output',type=Path);p.add_argument('--base',type=Path,default=Path(__file__).with_name('mixed-appearance-study.py'));a=p.parse_args()
 s=runpy.run_path(str(a.base));load=s['load'];fit=s['fit']
 with zipfile.ZipFile(a.materials) as z:m=[load(z,f'material-{i}','material') for i in (11,22,33)]
 with zipfile.ZipFile(a.heads) as z:h=[load(z,f'view-{i}','head') for i in range(4)]
 with zipfile.ZipFile(a.pbr) as z:t=[load(z,f'pbr-{i}','material') for i in (66,77)]
 w,b,v,c=fit(m[:2]+h[:3]);assert all(d['meta']['split']=='train' for d in m[:2]+h[:3])
 # Same inference for all modes. Geometry mask is privileged evaluation data.
 def predict(d,mode):
  x=d['x'];r=np.clip(np.maximum(d['f']@w+b,0)@v+c,-.15,.15)
  if mode=='identity':return x
  if mode=='half':r=r*.5
  if mode in ('color_guard','color_guard_half'):
   # Protect low-chroma areas and highlights, not a metal classifier.
   hi=x.max(1,keepdims=True);lo=x.min(1,keepdims=True)
   chroma=(hi-lo)/np.maximum(hi,.08)
   gain=np.clip((chroma-.08)/.22,0,1)*np.clip((.98-hi)/.20,0,1)
   r=r*gain*(.5 if mode=='color_guard_half' else 1.)
  shape=d['meta']['source'];hh,ww=shape['height'],shape['width'];mask=d['mask'].reshape(hh,ww);pad=np.pad(mask,1,mode='edge');n=sum(pad[j:j+hh,i:i+ww].astype('f4') for j in range(3) for i in range(3));gate=(mask*np.clip((n-4)/5,0,1)).reshape(-1,1)
  return np.clip(x+r*gate,0,1)
 modes=['identity','joint','half','color_guard','color_guard_half']
 def evaluate(data):
  out={}
  for d in data:
   mask=d['mask'];idx=d['idx'];regions={'head':mask} if d['family']=='head' else {k:mask&(idx==i) for i,k in enumerate(['skin_proxy','fabric','leather','metal','floor'],1)};regions['background']=~mask
   for mode in modes:
    pred=predict(d,mode);np.testing.assert_array_equal(pred[~mask],d['x'][~mask]);err=np.abs(pred-d['y']).mean(1)
    for key,r in regions.items():
     if not r.any():continue
     z=out.setdefault(key,{'pixels':int(0),**{k:0. for k in modes}});z[mode]+=float(err[r].sum())
     if mode=='identity':z['pixels']+=int(r.sum())
  for z in out.values():
   for mode in modes:z[mode]/=z['pixels']
  return out
 val=evaluate([m[2],h[3]])
 # No PBR data in selection. Equal-region relative MAE plus maximum regression penalty.
 def score(mode):
  ratios=[z[mode]/max(z['identity'],1e-8) for k,z in val.items() if k!='background'];return float(np.mean(ratios)+max(0,max(ratios)-1))
 scores={mode:score(mode) for mode in modes};selected=min(scores,key=scores.get);pbr=evaluate(t)
 for d in t:
  sh=d['meta']['source'];hh,ww=sh['height'],sh['width'];img=np.concatenate([q.reshape(hh,ww,3) for q in (d['x'],predict(d,'joint'),predict(d,selected),d['y'])],axis=1);Image.fromarray(np.uint8(img*255+.5)).save(a.output.parent/(d['name']+'-guard.png'))
 out={'development_only':True,'parameters':375,'macs_per_pixel':360,'modes':modes,'selected_on_prior_validation':selected,'validation_scores':scores,'validation':val,'pbr_development':pbr,'limitations':'Previously inspected scenes, no independent blind test. Privileged mask. RGB guard is heuristic, not material recognition; no GPU timing or released weights.'}
 a.output.write_text(json.dumps(out,indent=2,allow_nan=False)+'\n');print(json.dumps(out,indent=2,allow_nan=False))
if __name__=='__main__':main()
