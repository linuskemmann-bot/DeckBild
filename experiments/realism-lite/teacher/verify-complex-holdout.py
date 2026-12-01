"""No fitting or candidate selection: evaluate frozen SDR and HDR weights
on new, perspective-rendered scenes. Not a real-game or HDR display proof.
"""
import argparse,json,hashlib,runpy,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
T=runpy.run_path(str(HERE/'train-presentation.py'))
C=runpy.run_path(str(HERE/'context-presentation.py'))
S=runpy.run_path(str(HERE/'presentation-strength-study.py'))
R=runpy.run_path(str(HERE/'robust-presentation.py'))
H=runpy.run_path(str(HERE/'hdr-presentation-quality.py'))
P=runpy.run_path(str(HERE/'prepare_tensors.py'))
def frozen(path,name,gate,sha=None):
    with zipfile.ZipFile(path) as z:
      def read(s):
        found=[n for n in z.namelist() if n==s or n.endswith('/'+s)]
        assert len(found)==1
        return json.loads(z.read(found[0]))
      report=read('report.json');m=read(name+'.json')
      assert report['decisions'][name][gate] is True and m['runtime_approved'] is False
    w=np.asarray(m['weights'],dtype='<f4')
    assert w.shape==(375,) and np.isfinite(w).all() and hashlib.sha256(w.tobytes()).hexdigest()==m['sha256']
    if sha:assert m['sha256']==sha
    return m,w
def measure(x,y,out,regions):
    return {r:{'identity':float(np.abs(x[m]-y[m]).mean()),'candidate':float(np.abs(out[m]-y[m]).mean()),'change':float(np.abs(out[m]-x[m]).mean())} for r,m in regions.items() if m.any()}
def decide(cases,hdr=False):
    regs=['skin_proxy','fabric','leather','floor','metal']
    ratios={r:float(np.mean([c[r]['candidate']/max(c[r]['identity'],1e-8) for c in cases])) for r in regs}
    mean=float(np.mean([1-ratios[r] for r in regs[:-1]]))
    worst=max(c[r]['candidate']/max(c[r]['identity'],1e-8)-1 for c in cases for r in regs)
    bg=float(np.mean([c.get('background',{'change':0})['change'] for c in cases]))
    critical=all(ratios[r]<=1.02 for r in ('floor','metal'))
    return {'relative_error':ratios,'mean_material_improvement':mean,'worst_region_regression':float(worst),'critical_no_regression':bool(critical),'background_mean_change':bg,
        'quality_gate':bool(mean>=.05 and worst<=.15 and critical and (hdr or bg<=.003))}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('sdr','hdr','renders','output'):p.add_argument(n,type=Path)
    a=p.parse_args();a.output.mkdir(exist_ok=True,parents=True)
    sm,sw=frozen(a.sdr,'wide_axial_2028','development_gate','09e403fb1362bf742f32ce96c5d960626c03760789fd18a9afa54f40d2e3ef38')
    hm,hw=frozen(a.hdr,'cap_0.08_2032','development_gate')
    assert sm['cap']==hm['cap']==.08 and hm['encoding']=='scRGB'
    assert sm['sample_offsets_yx']==[list(v) for v in C['OFFSETS']['wide_axial']]
    params=[sw[:324].reshape(12,27).T,sw[324:336],sw[336:348],sw[372]]
    np.testing.assert_array_equal(T['flatten'](params),sw)
    sdr=[];hdr=[];phase=[];ids=[]
    for seed in (2191,2317,2441):
      root=a.renders/f'complex-material-{seed}'
      m=json.loads((root/'manifest.json').read_text());ids.append(m['scene_sha256']);assert m['split']=='test'
      for n in ('input','target'):
        path=root/(n+'.exr')
        assert hashlib.sha256(path.read_bytes()).hexdigest()==m['files'][n]['sha256']
      x=P['read_exr'](root/'input.exr','ViewLayer');y=P['read_exr'](root/'target.exr','ViewLayer')
      h,w=m['height'],m['width'];d=P['prepare'](x,y,(h,w))
      mask=d['valid'];idx=d['object_index']
      regions={k:mask&(idx==i) for i,k in enumerate(['skin_proxy','fabric','leather','metal','floor'],1)}
      regions['background']=~mask
      assert all(regions[r].any() for r in ('skin_proxy','fabric','leather','metal','floor'))
      flat={k:v.ravel() for k,v in regions.items()}
      data=dict(name=str(seed),family='material',x=d['input'].reshape(-1,3),y=d['target'].reshape(-1,3),mask=mask.ravel(),idx=idx.ravel(),pools=[np.flatnonzero(r) for r in flat.values() if r.any()],meta={'source':m})
      model=(.08,params,None)
      out=R['full'](C['prepare'](data,'wide_axial'),model).reshape(h,w,3)
      sdr.append(measure(d['input'],d['target'],out,regions))
      phase.append(C['phase']([data],'wide_axial',model))
      Image.fromarray(np.uint8(np.clip(np.concatenate([d['input'],out,d['target']],1),0,1)*255+.5)).save(a.output/f'sdr-{seed}.png')
      for exp in (.5,1.,2.,4.):
        src=x['rgb']*exp;target=y['rgb']*exp
        out,gain=H['render'](src,hw,.08)
        assert np.isfinite(out).all()
        hdr.append(measure(src,target,out,regions))
        Image.fromarray(np.uint8(np.clip(np.concatenate([H['code'](v) for v in (src,out,target)],1),0,1)*255+.5)).save(a.output/f'hdr-{seed}-{exp}.png')
    assert len(set(ids))==3
    report={'sdr_model_sha256':sm['sha256'],'hdr_model_sha256':hm['sha256'],'sdr':decide(sdr),'hdr':decide(hdr,True),'sdr_phase':phase,'sdr_cases':sdr,'hdr_cases':hdr,
        'limitations':'Fresh synthetic complex scenes only, no face identity or actual gameplay. HDR quality uses scene-linear light and arbitrary exposures; background change reported in linear units. No runtime promotion.'}
    (a.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
