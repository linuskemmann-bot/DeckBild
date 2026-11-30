"""Development-only metal-mask sensitivity; no claim of game material detection."""
import argparse,runpy,zipfile,json
from pathlib import Path
import numpy as np
from PIL import Image

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('materials',type=Path);p.add_argument('heads',type=Path);p.add_argument('pbr',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 s=runpy.run_path(str(Path(__file__).with_name('mixed-appearance-study.py')));load=s['load']
 with zipfile.ZipFile(a.materials) as z:m=[load(z,f'material-{i}','material') for i in (11,22)]
 with zipfile.ZipFile(a.heads) as z:h=[load(z,f'view-{i}','head') for i in range(3)]
 with zipfile.ZipFile(a.pbr) as z:t=[load(z,f'pbr-{i}','material') for i in (66,77)]
 assert all(d['meta']['split']=='train' for d in m+h) and all(d['meta']['split']=='test' for d in t)
 w,b,v,c=s['fit'](m+h)
 results={}; rng=np.random.default_rng(814)
 for d in t:
  x,y,mask,idx=d['x'],d['y'],d['mask'],d['idx'];sh=d['meta']['source'];hh,ww=sh['height'],sh['width'];mm=mask.reshape(hh,ww);pad=np.pad(mm,1,mode='edge');n=sum(pad[j:j+hh,i:i+ww].astype('f4') for j in range(3) for i in range(3));gate=(mm*np.clip((n-4)/5,0,1)).reshape(-1,1)
  r=np.clip(np.maximum(d['f']@w+b,0)@v+c,-.15,.15)*gate
  metal=mask&(idx==4); other=mask&~metal
  # Sensitivity to mask corruption, not a model of real error distributions.
  for recall in (0.,.5,.9,1.):
   for fp in (0.,.1,.25):
    predmask=metal&(rng.random(len(mask))<recall) | (other&(rng.random(len(mask))<fp))
    pred=np.clip(x+r*(~predmask[:,None]),0,1)
    np.testing.assert_array_equal(pred[~mask],x[~mask])
    key=f'recall={recall},false_positive={fp}'; row=results.setdefault(key,{})
    for i,name in enumerate(('skin_proxy','fabric','leather','metal','floor'),1):
     sel=mask&(idx==i);z=row.setdefault(name,[0,0.,0.]);z[0]+=int(sel.sum());z[1]+=float(np.abs(x[sel]-y[sel]).sum()/3);z[2]+=float(np.abs(pred[sel]-y[sel]).sum()/3)
  oracle=np.clip(x+r*(~metal[:,None]),0,1);base=np.clip(x+r,0,1);sheet=np.concatenate([q.reshape(hh,ww,3) for q in (x,base,oracle,y)],axis=1);Image.fromarray(np.uint8(sheet*255+.5)).save(a.output.parent/(d['name']+'-oracle.png'))
 out={k:{n:{'pixels':z[0],'identity':z[1]/z[0],'model':z[2]/z[0]} for n,z in row.items()} for k,row in results.items()}
 a.output.write_text(json.dumps({'development_only':True,'mask':'privileged object labels, simulated independent random false positives/negatives','results':out},indent=2,allow_nan=False)+'\n')
 for k in ('recall=0.0,false_positive=0.0','recall=0.5,false_positive=0.0','recall=0.9,false_positive=0.0','recall=1.0,false_positive=0.0','recall=1.0,false_positive=0.25'):
  print(k, {n:round(z['model'],6) for n,z in out[k].items()})
if __name__=='__main__':main()
