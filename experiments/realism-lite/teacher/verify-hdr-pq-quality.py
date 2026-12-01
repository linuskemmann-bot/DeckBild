"""Quantized HDR10 quality on previously frozen, unseen-at-training scenes."""
import argparse,json,runpy
from pathlib import Path
import numpy as np
HERE=Path(__file__).parent
H=runpy.run_path(str(HERE/'verify-hdr-direct-holdout.py'))
D=H['D']
Q=runpy.run_path(str(HERE/'pq-direct-reference.py'))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('candidate','renders','output'):p.add_argument(n,type=Path)
    a=p.parse_args();a.output.mkdir(exist_ok=True,parents=True)
    model,params=H['candidate'](a.candidate)
    cases=[];gamut_bypass=[]
    for seed in (4019,4177,4297,4441):
      (x,y,mask,idx),m=H['pair'](a.renders/f'hdr-direct-blind-{seed}')
      regions={k:mask&(idx==i) for i,k in enumerate(['skin_proxy','fabric','leather','metal','floor'],1)}
      regions['background']=~mask
      for exp in (.5,1.,2.,4.):
        src=np.maximum((x*exp)@Q['MI'].T,0);target=np.maximum((y*exp)@Q['MI'].T,0)
        q=Q['quantize'](src);out,protected,base=Q['render'](q,params)
        corrected=Q['decode'](out.astype('f8')/1023)/80
        gamut_bypass.append(float(protected.mean()))
        cases.append({r:{n:{'mae':float(np.abs(v[rr]-target[rr]).mean()),'change':float(np.abs(v[rr]-base[rr]).mean())} for n,v in {'identity':base,'candidate':corrected}.items()} for r,rr in regions.items() if rr.any()})
    quality=D['assess'](cases,'candidate')
    report={'model_sha256':model['sha256'],'encoding':'BT2020_ST2084_10bit','quality':quality,'protected_pixel_fraction':float(np.mean(gamut_bypass)),'quality_gate':quality['development_gate'],'cases':cases,
      'limitations':'Frozen model on synthetic 10-bit PQ representations of previously unseen-at-training linear renders. No real HDR display or game hardware evidence.'}
    (a.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
