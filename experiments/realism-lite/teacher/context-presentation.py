"""Same-cost spatial context ablation. The previously seen holdouts are
development data; no claim of independent evaluation or runtime promotion.
Nine RGB samples (27 inputs), 12 hidden units, 375 stored weights in all cases.
"""
import argparse,hashlib,json,runpy,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
T=runpy.run_path(str(HERE/'train-presentation.py'))
S=runpy.run_path(str(HERE/'presentation-strength-study.py'))
R=runpy.run_path(str(HERE/'robust-presentation.py'))
LOCAL=[(y,x) for y in (-1,0,1) for x in (-1,0,1)]
OFFSETS={'local':LOCAL,
         'wide_diagonal':[(3*y,3*x) if x and y else (y,x) for y,x in LOCAL],
         'wide_axial':[(3*y,3*x) if bool(x)!=bool(y) else (y,x) for y,x in LOCAL]}
def prepare(d,mode):
    a=R['attach'](d)
    h,w=d['meta']['source']['height'],d['meta']['source']['width']
    low=d['x'].reshape(h//4,4,w//4,4,3).mean((1,3)).astype('f2').astype('f4')
    lh,lw=low.shape[:2];pad=np.pad(low,((3,3),(3,3),(0,0)),mode='edge')
    a['patches']=np.concatenate([pad[3+y:3+y+lh,3+x:3+x+lw] for y,x in OFFSETS[mode]],-1).reshape(-1,27)-.5
    return a
def phase(items,mode,model):
    values=[];p99=[]
    for d in items:
      a=prepare(d,mode);h,w=d['meta']['source']['height'],d['meta']['source']['width']
      x=d['x'].reshape(h,w,3);base=(R['full'](a,model)-d['x']).reshape(h,w,3)
      pad=np.pad(x,((4,4),(4,4),(0,0)),mode='edge')
      for dy,dx in ((0,1),(0,2),(0,3),(1,0),(2,0),(3,0),(1,1)):
        shifted=pad[4-dy:4-dy+h,4-dx:4-dx+w].copy()
        b=prepare({**d,'x':shifted.reshape(-1,3)},mode)
        delta=(R['full'](b,model)-b['d']['x']).reshape(h,w,3)
        err=np.abs(delta[16+dy:h-16+dy,16+dx:w-16+dx]-base[16:h-16,16:w-16])
        values.append(float(err.mean()));p99.append(float(np.quantile(err,.99)))
    return {'cases':len(values),'mean':float(np.mean(values)),'worst_p99':max(p99),
            'synthetic_gate':bool(np.mean(values)<=.003 and max(p99)<=.025)}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('materials','heads','pbr','independent','previous','fresh','output'):p.add_argument(n,type=Path)
    a=p.parse_args();a.output.mkdir(exist_ok=True,parents=True)
    load=runpy.run_path(str(HERE/'mixed-appearance-study.py'))['load']
    def read(path,names,fam):
      with zipfile.ZipFile(path) as z:
        def unique(name):
          suffix=name+'/pair.npz';found=[n for n in z.namelist() if n==suffix or n.endswith('/'+suffix)]
          assert len(found)==1,(suffix,found)
          return found[0].rsplit('/',1)[0]
        return [load(z,unique(n),fam) for n in names]
    old=read(a.materials,['material-11','material-22'],'material')+read(a.heads,[f'view-{i}' for i in range(3)],'head')
    extra=read(a.previous,[f'blind-material-{i}' for i in (608,731,862,947)],'material')
    fresh=read(a.fresh,[f'robust-holdout-{i}' for i in (1103,1229,1357,1481)],'material')
    train=old+extra[:3]+fresh[:3]
    val=read(a.materials,['material-33'],'material')+read(a.heads,['view-3'],'head')+extra[3:]+fresh[3:]
    dev=read(a.pbr,['pbr-66','pbr-77'],'material')+read(a.independent,[f'renders/view-{i}' for i in range(4)],'head')
    ids=[d['meta']['source']['scene_sha256'] for d in train+val+dev]
    assert len(set(ids))==len(ids)
    candidates={};scores={};validation={}
    for mode in OFFSETS:
      items=[prepare(d,mode) for d in train]
      checks=[prepare(d,mode) for d in val]
      for seed in (2028,2029):
        name=f'{mode}_{seed}'
        model=(.08,R['fit'](items,seed,.08,5.,6000),None)
        candidates[name]=(mode,model)
        report=S['evaluate'](checks,{name:model})
        validation[name]=report
        scores[name]=S['score'](report,name)
    selected=min(scores,key=scores.get)
    by_mode={m:min((n for n in candidates if candidates[n][0]==m),key=scores.get) for m in OFFSETS}
    results={};decisions={};phase_results={}
    regions=['skin_proxy','fabric','leather','floor']
    for name in by_mode.values():
        mode,model=candidates[name]
        report=S['evaluate']([prepare(d,mode) for d in dev],{name:model})
        results[name]=report
        shift=phase(val+dev,mode,model);phase_results[name]=shift
        improvement=float(np.mean([1-report[r]['mae'][name]/max(report[r]['mae']['identity'],1e-8) for r in regions]))
        q={'material_improvement':improvement,'critical_no_regression':all(report[r]['mae'][name]<=report[r]['mae']['identity']+.001 for r in ['floor','metal','head']),
           'background_mean_change':report['background']['changed'][name],'phase_gate':shift['synthetic_gate']}
        q['development_gate']=bool(improvement>=.05 and q['critical_no_regression'] and q['background_mean_change']<=.003 and q['phase_gate'])
        decisions[name]=q
        weights=T['flatten'](model[1]);assert weights.shape==(375,) and np.isfinite(weights).all()
        (a.output/(name+'.json')).write_text(json.dumps({'parameters':375,'weights':weights.tolist(),'cap':.08,'sample_offsets_yx':OFFSETS[mode],
            'sha256':hashlib.sha256(weights.astype('<f4').tobytes()).hexdigest(),'runtime_approved':False},indent=2)+'\n')
    for i,d in enumerate(dev):
        h,w=d['meta']['source']['height'],d['meta']['source']['width']
        images=[d['x']]
        for name in by_mode.values():
            mode,model=candidates[name]
            out=R['full'](prepare(d,mode),model)
            assert np.isfinite(out).all() and out.min()>=0 and out.max()<=1.000001
            images.append(out)
        images.append(d['y'])
        Image.fromarray(np.uint8(np.clip(np.concatenate([v.reshape(h,w,3) for v in images],1),0,1)*255+.5)).save(a.output/f'comparison-{i}.png')
    report={'development_only':True,'selected_by_validation':selected,'selected_by_mode':by_mode,'scores':scores,'decisions':decisions,
      'phase':phase_results,'evaluation':results,'columns':['original',*by_mode.values(),'target'],
      'limitations':'All scenes previously inspected. Same nominal 360 MAC per low pixel; cache behavior and hardware cost unmeasured. New offsets require shader change. No HDR, true motion or game proof; no runtime promotion.'}
    (a.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
