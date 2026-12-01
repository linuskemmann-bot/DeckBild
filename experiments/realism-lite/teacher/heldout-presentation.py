"""Frozen 4%/8% candidates on newly generated lighting/material scenes.
No model selection, retraining or cap tuning using these held-out scenes.
Training reproducibly uses the exact previous seed/cap and fixed data.
"""
import argparse,json,runpy,zipfile,hashlib
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
T=runpy.run_path(str(HERE/'train-presentation.py'))
S=runpy.run_path(str(HERE/'presentation-strength-study.py'))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('materials','heads','blind','output'):p.add_argument(n,type=Path)
    a=p.parse_args();a.output.mkdir(exist_ok=True,parents=True)
    load=runpy.run_path(str(HERE/'mixed-appearance-study.py'))['load']
    def read(path,names,fam):
      with zipfile.ZipFile(path) as z:return [T['prepare'](load(z,n,fam)) for n in names]
    train=read(a.materials,['material-11','material-22'],'material')+read(a.heads,[f'view-{i}' for i in range(3)],'head')
    assert all(t['d']['meta']['split']=='train' for t in train)
    # Freeze and hash models before loading the new held-out archive.
    models={f'cap_{cap:.2f}':(cap,T['fit'](train,seed,5000,cap=cap),None) for cap,seed in ((.04,2027),(.08,2028))}
    hashes={}
    for name,(cap,params,_) in models.items():
      w=T['flatten'](params);assert w.shape==(375,) and np.isfinite(w).all()
      hashes[name]=hashlib.sha256(w.astype('<f4').tobytes()).hexdigest()
      (a.output/(name+'.json')).write_text(json.dumps({'parameters':375,'weights':w.tolist(),'cap':cap,'sha256':hashes[name],'runtime_approved':False},indent=2)+'\n')
    print('frozen_model_hashes='+json.dumps(hashes),flush=True)
    items=read(a.blind,[f'blind-material-{i}' for i in (608,731,862,947)],'material')
    assert all(t['d']['meta']['split']=='test' for t in items)
    ids=[t['d']['meta']['source']['scene_sha256'] for t in train+items]
    assert len(set(ids))==len(ids)
    pooled=S['evaluate'](items,models)
    cases={}
    for i,item in enumerate(items):
      d=item['d'];h,ww=d['meta']['source']['height'],d['meta']['source']['width'];ix=np.arange(h*ww)
      cases[d['name']]=S['evaluate']([item],models)
      images=[d['x'].reshape(h,ww,3)]
      for model in models.values():
        out=np.concatenate([S['predict'](item,model,j) for j in np.array_split(ix,max(1,len(ix)//4096))])
        assert np.isfinite(out).all() and out.min()>=0 and out.max()<=1.000001
        images.append(out.reshape(h,ww,3))
      images.append(d['y'].reshape(h,ww,3))
      Image.fromarray(np.uint8(np.clip(np.concatenate(images,1),0,1)*255+.5)).save(a.output/f'comparison-{i}.png')
    decisions={}
    regions=['skin_proxy','fabric','leather','floor']
    for name in models:
      improvement=float(np.mean([1-pooled[r]['mae'][name]/max(pooled[r]['mae']['identity'],1e-8) for r in regions]))
      metal_ok=pooled['metal']['mae'][name]<=pooled['metal']['mae']['identity']+.001
      worst=max(s[r]['mae'][name]/max(s[r]['mae']['identity'],1e-8)-1 for s in cases.values() for r in regions+['metal'])
      bg=pooled['background']['changed'][name]
      decisions[name]={'mean_material_improvement':improvement,'metal_ok':bool(metal_ok),'worst_scene_region_relative_regression':float(worst),'background_mean_change':bg,
        'heldout_material_gate':bool(improvement>=.05 and metal_ok and bg<=.003 and worst<=.15)}
    report={'frozen_model_sha256':hashes,'cases':cases,'pooled':pooled,'decisions':decisions,'columns':['original',*models,'target'],
      'limitations':'New procedural material scenes, same controlled Blender teacher family. Not real game, no new face identities, no HDR or temporal proof. No runtime promotion.'}
    (a.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
