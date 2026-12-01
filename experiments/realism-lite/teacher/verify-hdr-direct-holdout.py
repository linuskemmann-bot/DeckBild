"""Unseen HDR scene and spatial stability validation, frozen weights only."""
import argparse,hashlib,json,runpy,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
D=runpy.run_path(str(HERE/'hdr-direct-gain.py'))
P=D['P'];H=D['H'];T=D['T']
def candidate(archive):
    name='axial_0.12_2053'
    with zipfile.ZipFile(archive) as z:
      def read(s):
        found=[n for n in z.namelist() if n==s or n.endswith('/'+s)]
        assert len(found)==1
        return json.loads(z.read(found[0]))
      report=read('report.json');m=read(name+'.json')
      assert report['selected_by_validation']==name and report['decisions'][name]['development_gate']
    assert m['cap']==.12 and m['output']=='direct_linear_gain' and m['receptive_field']=='axial' and m['runtime_approved'] is False
    w=np.asarray(m['weights'],dtype='<f4')
    assert w.shape==(375,) and np.isfinite(w).all() and hashlib.sha256(w.tobytes()).hexdigest()==m['sha256']=='fd70aa9af297b8ed9016585f40f2b74d02aa4698350327a9a21a74740f41782f'
    params=[w[:324].reshape(12,27).T,w[324:336],w[336:348],w[372]]
    np.testing.assert_array_equal(T['flatten'](params),w)
    return m,params
def pair(root):
    m=json.loads((root/'manifest.json').read_text())
    for n in ('input','target'):
      path=root/(n+'.exr')
      assert hashlib.sha256(path.read_bytes()).hexdigest()==m['files'][n]['sha256']
    x,y=[P['read_exr'](root/(n+'.exr'),'ViewLayer') for n in ('input','target')]
    check=P['prepare'](x,y,(m['height'],m['width']))
    assert m['split']=='test'
    return (x['rgb'],y['rgb'],check['valid'],check['object_index']),m
def correction(a,params):
    return D['full'](a,params,.12,D['direct'])
def phase(data,exp,params):
    x,y,m,i=data;h,w=x.shape[:2]
    base=D['prepare'](data,exp,'axial')
    v=base['src'].reshape(h,w,3)
    residual=(correction(base,params).reshape(h,w,3)-v)/np.maximum(v.max(2,keepdims=True),.1)
    pad=np.pad(x,((4,4),(4,4),(0,0)),mode='edge')
    errors=[]
    for dy,dx in ((0,1),(0,2),(0,3),(1,0),(2,0),(3,0),(1,1)):
      shifted=pad[4-dy:4-dy+h,4-dx:4-dx+w].copy()
      a=D['prepare']((shifted,y,m,i),exp,'axial')
      v=a['src'].reshape(h,w,3)
      r=(correction(a,params).reshape(h,w,3)-v)/np.maximum(v.max(2,keepdims=True),.1)
      err=np.abs(r[16+dy:h-16+dy,16+dx:w-16+dx]-residual[16:h-16,16:w-16])
      errors.append({'mean':float(err.mean()),'p99':float(np.quantile(err,.99))})
    return errors
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('candidate','renders','output'):p.add_argument(n,type=Path)
    a=p.parse_args();a.output.mkdir(exist_ok=True,parents=True)
    model,params=candidate(a.candidate);cases=[];phases=[];ids=[]
    for seed in (4019,4177,4297,4441):
      data,m=pair(a.renders/f'hdr-direct-blind-{seed}');ids.append(m['scene_sha256'])
      h,w=data[0].shape[:2]
      for exp in (.5,1.,2.,4.):
        item=D['prepare'](data,exp,'axial');x=item['src'];y=item['target']
        out=correction(item,params)
        assert np.isfinite(out).all()
        np.testing.assert_array_equal(out[item['gate']==0],x[item['gate']==0])
        assert np.all(np.abs(out-x)<=np.abs(x)*(.12+1e-6)+1e-7)
        cases.append({r:{n:{'mae':float(np.abs(v[mask]-y[mask]).mean()),'change':float(np.abs(v[mask]-x[mask]).mean())} for n,v in {'identity':x,'candidate':out}.items()} for r,mask in item['regions'].items() if mask.any()})
        sheet=np.concatenate([H['code'](v.reshape(h,w,3)) for v in (x,out,y)],1)
        Image.fromarray(np.uint8(H['clip'](sheet)*255+.5)).save(a.output/f'comparison-{seed}-{exp}.png')
      phases.extend(phase(data,1.,params));phases.extend(phase(data,4.,params))
    assert len(set(ids))==4
    q=D['assess'](cases,'candidate')
    phase_report={'cases':len(phases),'mean':float(np.mean([v['mean'] for v in phases])),'worst_p99':max(v['p99'] for v in phases)}
    phase_report['passed']=bool(phase_report['mean']<=.003 and phase_report['worst_p99']<=.025)
    report={'model_sha256':model['sha256'],'selected_before_holdout':True,'quality':q,'phase':phase_report,'quality_gate':bool(q['development_gate'] and phase_report['passed']),'cases':cases,
      'limitations':'Frozen model on four new synthetic scenes, 16 exposures, 56 spatial shifts. No engine motion, HDR10 quality, display or Deck hardware claims.'}
    (a.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
