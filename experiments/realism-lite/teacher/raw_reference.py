"""Raw scene-linear replay export, separate from SDR proxy and teacher target.
A rerender receives its own provenance. Do not silently substitute old input.
"""
import argparse,json
from pathlib import Path
import numpy as np
from prepare_tensors import read_exr,prepare,proxy
from sequence_dataset import validate,sha,backward_flow
def run(raw,old,out):
    base=validate(old);out.mkdir(parents=True,exist_ok=False)
    m=json.loads((raw/'sequence.json').read_text());h,w=m['height'],m['width']
    old_clip=next(c for c in base['clips'] if c['clip_id']==m['clip_id'])
    fields=[];targets=[];receipt=[];prev=None
    for i,fr in enumerate(m['frames']):
        assert fr['frame']==i and fr['reset']==(i==0)
        root=raw/fr['directory'];p=json.loads((root/'manifest.json').read_text())
        assert p['encoding']=='scene-linear multilayer EXR' and p['license']=='CC0-1.0' and p['split']==m['split']
        raw_pass=[]
        for n in ('input','target'):
            path=root/(n+'.exr');f=p['files'][n];assert f['file']==path.name and path.stat().st_size==f['bytes'] and sha(path)==f['sha256']
            raw_pass.append(read_exr(path,'ViewLayer'))
        a,b=raw_pass;data=prepare(a,b,(h,w))
        mv=np.zeros((h,w,2),'f4') if prev is None else backward_flow(fr,prev,data['object_index'])
        mv=np.where(data['valid'][...,None],mv,0).astype('f4')
        fields.append({'color_linear':a['rgb'],'depth_m':data['depth'],'motion_px':mv,'geometry_valid':data['valid']})
        targets.append(b['rgb']);receipt.append({'frame':i,'reset':i==0,'input_exr_sha256':p['files']['input']['sha256'],'target_exr_sha256':p['files']['target']['sha256'],'manifest_sha256':sha(root/'manifest.json')})
        prev=fr
    values={k:np.stack([f[k] for f in fields]) for k in fields[0]}
    values['reset']=np.arange(len(fields))==0
    assert all(np.isfinite(v).all() for v in values.values()) and np.isfinite(targets).all()
    source=out/'source.npz';target=out/'teacher.npz'
    np.savez_compressed(source,**values);np.savez_compressed(target,color_linear=np.stack(targets))
    with np.load(old/old_clip['file'],allow_pickle=False) as z:
        a=proxy(values['color_linear']);b=proxy(np.stack(targets))
        comparison={'source_proxy_max_delta':float(np.max(np.abs(a-z['input']))),'target_proxy_max_delta':float(np.max(np.abs(b-z['target']))),'geometry_exact':bool(np.array_equal(values['geometry_valid'],z['geometry'])),'motion_exact':bool(np.array_equal(values['motion_px'],z['motion'])),'depth_exact':bool(np.array_equal(values['depth_m'],z['depth']))}
        comparison['exact_proxy_match']=comparison['source_proxy_max_delta']==0 and comparison['target_proxy_max_delta']==0 and comparison['geometry_exact'] and comparison['motion_exact'] and comparison['depth_exact']
    report={'schema':1,'clip_id':m['clip_id'],'shape':[len(fields),h,w],'encoding':'Blender scene-linear RGB, no shoulder or sRGB','projection':'orthographic; not native FFX perspective device depth','motion':'current-to-previous pixels','stage':'synthetic pre-UI','source_file':source.name,'source_sha256':sha(source),'teacher_file':target.name,'teacher_sha256':sha(target),'prior_dataset_sha256':sha(old/'dataset.json'),'prior_clip_sha256':old_clip['sha256'],'comparison':comparison,'frames':receipt,'native_provider_input':False,'external_reference_executed':False}
    (out/'raw-replay.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print('raw_replay_json='+json.dumps(report,allow_nan=False))
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('raw','old','out'):a.add_argument(n,type=Path)
    x=a.parse_args();run(x.raw,x.old,x.out)
