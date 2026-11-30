"""Conservative fixed-cost training ablation. Already inspected PBR scenes are development checks."""
import argparse,json,runpy,zipfile
from pathlib import Path
import numpy as np

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('materials',type=Path);p.add_argument('heads',type=Path);p.add_argument('pbr',type=Path);p.add_argument('output',type=Path);p.add_argument('--base',type=Path,default=Path(__file__).with_name('mixed-appearance-study.py'));a=p.parse_args()
 study=runpy.run_path(str(a.base));load=study['load'];metrics=study['metrics'];base=a.base.read_text();start=base.index('def fit(');end=base.index('\ndef metrics(',start);src=base[start:end].replace('def fit(data,steps=4000):','def fit(data,steps=4000,conservative=False):').replace('        e=(2*((o-target)+penalty*o)/o.size)', '''        if conservative:
            # Continuous penalty when teacher correction is small; training-only material labels.
            penalty=penalty+1.5*np.exp(-np.max(np.abs(target),axis=1,keepdims=True)/.025)
            if d['family']=='material':penalty=penalty+2.0*(d['idx'][i,None]==4)
        e=(2*((o-target)+penalty*o)/o.size)''')
 ns={'np':np};exec(src,ns);fit=ns['fit']
 with zipfile.ZipFile(a.materials) as z:m=[load(z,f'material-{i}','material') for i in (11,22,33,44,55)]
 with zipfile.ZipFile(a.heads) as z:h=[load(z,f'view-{i}','head') for i in range(4)]
 with zipfile.ZipFile(a.pbr) as z:t=[load(z,f'pbr-{i}','material') for i in (66,77)]
 assert all(d['meta']['split']=='train' for d in m[:2]+h[:3]);assert all(d['meta']['split']=='test' for d in t)
 models={'joint':fit(m[:2]+h[:3]),'conservative':fit(m[:2]+h[:3],conservative=True)}
 report={'development_only':True,'parameters':375,'macs_per_pixel':360,'train_only_penalties':'1.5 exp(-max RGB target residual / .025), plus 2 on synthetic metal training regions','pbr_development':metrics(t,models),'procedural_validation':metrics([m[2]],models),'head_development':metrics([h[3]],models),'no_weights_exported':True}
 a.output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
