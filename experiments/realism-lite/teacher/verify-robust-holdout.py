"""Exact frozen selected robust model; no retraining on fresh holdout."""
import argparse,hashlib,json,runpy,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
T=runpy.run_path(str(HERE/'train-presentation.py'))
S=runpy.run_path(str(HERE/'presentation-strength-study.py'))
R=runpy.run_path(str(HERE/'robust-presentation.py'))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('candidate','blind','output'):p.add_argument(n,type=Path)
    a=p.parse_args();a.output.mkdir(exist_ok=True,parents=True)
    name='robust_0.08_5_2029'
    with zipfile.ZipFile(a.candidate) as z:
        def unique(s):
            names=[n for n in z.namelist() if n==s or n.endswith('/'+s)]
            assert len(names)==1,(s,names)
            return names[0]
        report=json.loads(z.read(unique('report.json')))
        assert report['selected_by_validation']==name and report['decisions'][name]['development_gate']
        frozen=json.loads(z.read(unique(name+'.json')))
    raw=np.asarray(frozen['weights'],dtype='<f4')
    digest=hashlib.sha256(raw.tobytes()).hexdigest()
    assert raw.shape==(375,) and digest==frozen['sha256'] and frozen['cap']==.08 and frozen['runtime_approved'] is False
    params=[raw[:324].reshape(12,27).T,raw[324:336],raw[336:348],raw[372]]
    assert np.array_equal(T['flatten'](params),raw)
    models={name:(.08,params,None)}
    print('frozen_robust_model_sha256='+digest,flush=True)
    load=runpy.run_path(str(HERE/'mixed-appearance-study.py'))['load']
    with zipfile.ZipFile(a.blind) as z:
        items=[T['prepare'](load(z,f'robust-holdout-{i}','material')) for i in (1103,1229,1357,1481)]
    assert all(t['d']['meta']['split']=='test' for t in items)
    ids=[t['d']['meta']['source']['scene_sha256'] for t in items]
    assert len(set(ids))==4
    pooled=S['evaluate'](items,models)
    cases={}
    for i,item in enumerate(items):
        d=item['d'];h,w=d['meta']['source']['height'],d['meta']['source']['width']
        cases[d['name']]=S['evaluate']([item],models)
        out=R['full'](item,models[name])
        assert np.isfinite(out).all() and out.min()>=0 and out.max()<=1.000001
        Image.fromarray(np.uint8(np.clip(np.concatenate([v.reshape(h,w,3) for v in (d['x'],out,d['y'])],1),0,1)*255+.5)).save(a.output/f'comparison-{i}.png')
    regions=['skin_proxy','fabric','leather','floor']
    improvement=float(np.mean([1-pooled[r]['mae'][name]/max(pooled[r]['mae']['identity'],1e-8) for r in regions]))
    worst=max(s[r]['mae'][name]/max(s[r]['mae']['identity'],1e-8)-1 for s in cases.values() for r in regions+['metal'])
    metal_ok=pooled['metal']['mae'][name]<=pooled['metal']['mae']['identity']+.001
    floor_ok=pooled['floor']['mae'][name]<=pooled['floor']['mae']['identity']+.001
    bg=pooled['background']['changed'][name]
    phase=R['phase_metrics'](items,models)
    decision=bool(improvement>=.05 and metal_ok and floor_ok and bg<=.003 and worst<=.15 and phase[name]['synthetic_gate'])
    report={'model':name,'sha256':digest,'mean_material_improvement':improvement,'worst_scene_region_relative_regression':float(worst),'metal_ok':bool(metal_ok),'floor_ok':bool(floor_ok),'background_mean_change':bg,'heldout_material_gate':decision,'phase':phase,'pooled':pooled,'cases':cases,'limitations':'Fresh procedural scenes only; no real-game, new face identity, HDR or temporal proof. No runtime promotion.'}
    (a.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
