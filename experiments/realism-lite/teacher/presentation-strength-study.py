"""Presentation-aware capacity ablation, fixed 375 parameters and GPU cost.
Compare stronger trained caps to a cheap constant-gain baseline. Selection
is based exclusively on development validation; all test assets were seen.
No weight promotion, no HDR or hardware claims.
"""
import argparse,json,runpy,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
T=runpy.run_path(str(HERE/'train-presentation.py'))
LUMA=T['LUMA']
def predict(item,model,ix):
    cap,params,gain=model
    if params is not None:return T['predict'](item,params,ix,cap=cap)
    # Same edge/highlight and bilateral-confidence gate as neural output.
    bounded=np.minimum(gain*item['gate'][ix],item['headroom'][ix])
    return item['d']['x'][ix]*(1+bounded[:,None])
def evaluate(items,models):
    sums={}
    for item in items:
      d=item['d'];x=d['x'];y=d['y'];m=d['mask'];idx=d['idx']
      regions={'head':m} if d['family']=='head' else {k:m&(idx==j) for j,k in enumerate(['skin_proxy','fabric','leather','metal','floor'],1)}
      regions['background']=~m
      out={'identity':x}
      indices=np.arange(len(x))
      for name,model in models.items():
        out[name]=np.concatenate([predict(item,model,ix) for ix in np.array_split(indices,max(1,len(indices)//4096))])
      for r,mask in regions.items():
        if not mask.any():continue
        s=sums.setdefault(r,{'pixels':0,'mae':{n:0. for n in out},'changed':{n:0. for n in out}})
        s['pixels']+=int(mask.sum())
        for n,o in out.items():
          s['mae'][n]+=float(np.abs(o[mask]-y[mask]).sum()/3)
          s['changed'][n]+=float(np.abs(o[mask]-x[mask]).sum()/3)
    for s in sums.values():
      for k in ('mae','changed'):
        for n in s[k]:s[k][n]/=s['pixels']
    return sums
REGIONS=('skin_proxy','fabric','leather','floor','metal','head')
def score(results,name):
    # Equal weight by region, explicit worst critical regression and background penalty.
    rel=[results[r]['mae'][name]/max(results[r]['mae']['identity'],1e-8) for r in REGIONS]
    return float(np.mean(rel)+max(0.,max(rel[-2:])-1.)+10*results['background']['changed'][name])
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('materials','heads','pbr','independent','output'):p.add_argument(n,type=Path)
    a=p.parse_args();a.output.mkdir(exist_ok=True,parents=True)
    load=runpy.run_path(str(HERE/'mixed-appearance-study.py'))['load']
    def read(path,names,fam):
      with zipfile.ZipFile(path) as z:return [T['prepare'](load(z,n,fam)) for n in names]
    train=read(a.materials,['material-11','material-22'],'material')+read(a.heads,[f'view-{i}' for i in range(3)],'head')
    val=read(a.materials,['material-33'],'material')+read(a.heads,['view-3'],'head')
    test=read(a.pbr,['pbr-66','pbr-77'],'material')+read(a.independent,[f'renders/view-{i}' for i in range(4)],'head')
    assert all(t['d']['meta']['split']=='train' for t in train)
    assert all(t['d']['meta']['split']=='test' for t in test)
    baselines={f'constant_{g:+.2f}':(.12,None,g) for g in (-.12,-.08,-.04,-.02,0.,.02,.04,.08,.12)}
    learned={}
    for cap in (.04,.08,.12):
      for seed in (2027,2028,2029):
        name=f'cap_{cap:.2f}_seed_{seed}'
        learned[name]=(cap,T['fit'](train,seed,5000,cap=cap),None)
    bv=evaluate(val,baselines);lv=evaluate(val,learned)
    baseline=min(baselines,key=lambda n:score(bv,n))
    selected=min(learned,key=lambda n:score(lv,n))
    selected_by_cap={str(cap):min((n for n in learned if learned[n][0]==cap),key=lambda n:score(lv,n)) for cap in (.04,.08,.12)}
    models={baseline:baselines[baseline],**{n:learned[n] for n in selected_by_cap.values()}}
    results=evaluate(test,models)
    critical=['metal','head'];others=['skin_proxy','fabric','leather','floor']
    decisions={}
    for name in models:
      improvement=float(np.mean([1-results[r]['mae'][name]/max(results[r]['mae']['identity'],1e-8) for r in others]))
      q={'mean_material_improvement':improvement,'critical_no_regression':all(results[r]['mae'][name]<=results[r]['mae']['identity']+.001 for r in critical),'background_mean_change':results['background']['changed'][name],
         'mean_region_error_vs_constant_gain':float(np.mean([results[r]['mae'][name]/max(results[r]['mae'][baseline],1e-8) for r in REGIONS]))}
      q['development_gate']=bool(improvement>=.05 and q['critical_no_regression'] and q['background_mean_change']<=.003 and q['mean_region_error_vs_constant_gain']<=.98)
      decisions[name]=q
    cap,params,_=learned[selected];w=T['flatten'](params)
    assert w.shape==(375,) and np.isfinite(w).all()
    for i,item in enumerate(test):
      d=item['d'];h,ww=d['meta']['source']['height'],d['meta']['source']['width'];ix=np.arange(h*ww)
      images=[d['x'].reshape(h,ww,3)]
      for model in models.values():
        out=np.concatenate([predict(item,model,j) for j in np.array_split(ix,max(1,len(ix)//4096))])
        assert np.isfinite(out).all() and out.min()>=0 and out.max()<=1.000001
        images.append(out.reshape(h,ww,3))
      images.append(d['y'].reshape(h,ww,3))
      Image.fromarray(np.uint8(np.clip(np.concatenate(images,1),0,1)*255+.5)).save(a.output/f'comparison-{i}.png')
    (a.output/'candidate.json').write_text(json.dumps({'parameters':375,'weights':w.tolist(),'cap':cap,'selected':selected,'runtime_approved':False},indent=2)+'\n')
    report={'development_only':True,'selected_by_validation':selected,'constant_gain_selected_by_validation':baseline,
      'selected_by_cap':selected_by_cap,'validation_scores':{**{n:score(bv,n) for n in baselines},**{n:score(lv,n) for n in learned}},
      'test':results,'decisions':decisions,'columns':['original',*models,'target'],
      'limitations':'Previously seen assets; selected caps require corresponding shader changes; SDR CPU simulation, no game or temporal validation. No runtime promotion.'}
    (a.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
