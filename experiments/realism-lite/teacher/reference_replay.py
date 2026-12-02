"""Provider-neutral reference replay and actual ONNX comparison.
The replay contains only available synthetic inputs, no teacher/ID leakage.
External output is explicitly imported; never relabel a mock as NVIDIA.
"""
import argparse,json,re
from pathlib import Path
import numpy as np
from sequence_dataset import validate,sha,warp_indices
from scene_inputs import features
SCHEMA='deckbild-reference-replay-v1'
ENC='fixed shoulder + sRGB; source and target same transform'
KINDS={'official_nvidia','community_port','synthetic_control'}
def dump(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n')
def expect(condition,message):
    if not condition:raise ValueError(message)
def replay(root,out):
    m=validate(root);out.mkdir(parents=True,exist_ok=False);clips=[]
    for c in m['clips']:
        with np.load(root/c['file'],allow_pickle=False) as z:
            p=out/c['file'];np.savez_compressed(p,color=z['input'],depth_m=z['depth'],motion_px=z['motion'],geometry_valid=z['geometry'],reset=np.arange(c['shape'][0])==0)
        clips.append({'clip_id':c['clip_id'],'split':c['split'],'shape':c['shape'],'file':c['file'],'sha256':sha(p),'source_sha256':c['sha256']})
    dump(out/'replay.json',{'schema':SCHEMA,'dataset_sha256':sha(root/'dataset.json'),'encoding':ENC,'motion':'current-to-previous pixels, x right y down','depth':'orthographic camera distance in synthetic meters','stage':'synthetic pre-UI','native_provider_input':False,'raw_linear_color_available':False,'clips':clips})
    return check_replay(root,out)
def check_replay(root,replay_dir):
    dataset=validate(root);r=json.loads((replay_dir/'replay.json').read_text())
    expect(r['schema']==SCHEMA and r['dataset_sha256']==sha(root/'dataset.json') and r['encoding']==ENC,'wrong replay identity')
    expect(len(r['clips'])==len(dataset['clips']),'missing replay clips')
    for c,d in zip(r['clips'],dataset['clips']):
        expect(all(c[k]==d[k] for k in ('clip_id','split','shape','file')) and c['source_sha256']==d['sha256'],'replay order')
        p=replay_dir/c['file'];expect(sha(p)==c['sha256'],'replay hash')
        with np.load(p,allow_pickle=False) as a,np.load(root/d['file'],allow_pickle=False) as b:
            expect(set(a.files)=={'color','depth_m','motion_px','geometry_valid','reset'},'unexpected input field')
            for n,k in [('color','input'),('depth_m','depth'),('motion_px','motion'),('geometry_valid','geometry')]:
                expect(np.array_equal(a[n],b[k]),'replay values')
            expect(np.array_equal(a['reset'],np.arange(c['shape'][0])==0),'reset order')
    return r
def provenance(ref):
    expect(ref.get('kind') in KINDS,'unrecognized reference kind')
    for k in ('implementation','version','hardware','driver','precision','settings','license_basis','input_conversion'):
        expect(isinstance(ref.get(k),str) and bool(ref[k].strip()),'missing provenance '+k)
    expect(re.fullmatch('[a-f0-9]{64}',ref.get('binary_or_model_sha256','')) is not None,'missing binary/model hash')
    expect(ref.get('encoding')==ENC and ref.get('stage')=='synthetic pre-UI','unmatched reference encoding/stage')
    expect(ref.get('aligned') is True,'unaligned output')
def import_output(root,replay_dir,ref_dir):
    r=check_replay(root,replay_dir);m=json.loads((ref_dir/'reference.json').read_text());provenance(m)
    expect(m.get('replay_sha256')==sha(replay_dir/'replay.json'),'wrong reference replay')
    expect(len(m['clips'])==len(r['clips']),'missing reference frames')
    result={}
    for c,s in zip(m['clips'],r['clips']):
        expect(c['clip_id']==s['clip_id'] and c['file']==s['clip_id']+'.npy' and c['input_sha256']==s['sha256'],'reference order/input')
        p=ref_dir/c['file'];expect(sha(p)==c['sha256'],'reference output hash')
        x=np.load(p,allow_pickle=False);expect(x.dtype==np.float32 and x.shape==tuple(s['shape'])+(3,) and np.isfinite(x).all() and np.all((x>=0)&(x<=1)),'invalid output')
        result[c['clip_id']]=x
    return m,result
def control(root,replay_dir,out):
    r=check_replay(root,replay_dir);out.mkdir(parents=True,exist_ok=False);clips=[]
    for c in r['clips']:
        with np.load(replay_dir/c['file'],allow_pickle=False) as z:x=z['color']
        p=out/(c['clip_id']+'.npy');np.save(p,x,allow_pickle=False)
        clips.append({'clip_id':c['clip_id'],'file':p.name,'input_sha256':c['sha256'],'sha256':sha(p)})
    dump(out/'reference.json',{'kind':'synthetic_control','implementation':'identity replay control, NOT NVIDIA or community DLSS','version':'1','hardware':'CPU','driver':'not applicable','precision':'FP32','settings':'identity','license_basis':'original CC0 corpus','input_conversion':'none; exact proxy color','binary_or_model_sha256':sha(Path(__file__)),'encoding':ENC,'stage':'synthetic pre-UI','aligned':True,'replay_sha256':sha(replay_dir/'replay.json'),'clips':clips})
def feat(z):
    x,d,g,v=z['input'],z['depth'],z['geometry'],z['motion'];f=[];mask=[]
    for i in range(len(x)):
        j=max(0,i-1);a,b=features(x[i],d[i],g[i],v[i],g[i],x[j],d[j],g[j],reset=i==0);f.append(a);mask.append(b)
    return np.stack(f),np.stack(mask)
def metrics(x,z,reference=None):
    target=z['target'];orig=z['input'];res=x-orig;truth=target-orig
    out={'mae':float(np.abs(x-target).mean()),'identity_mae':float(np.abs(orig-target).mean()),'temporal_residual_mae':None,'materials':{}}
    vals=[]
    for i in range(1,len(x)):
        yy,xx,_=warp_indices(z['motion'][i]);m=z['history'][i]
        if m.any():vals.append(float(np.abs((res[i]-res[i-1,yy,xx])-(truth[i]-truth[i-1,yy,xx]))[m].mean()))
    out['temporal_residual_mae']=float(np.mean(vals)) if vals else None
    ids=z['object_index']
    for name,group in [('stone',[1,7,8]),('wood',[2,3,4]),('metal',[5]),('cloth',[6])]:
        m=np.isin(ids,group)
        if m.any():out['materials'][name]={'pixels':int(m.sum()),'mae':float(np.abs(x-target)[m].mean()),'identity_mae':float(np.abs(orig-target)[m].mean())}
    if reference is not None:out['reference_mae']=float(np.abs(x-reference).mean())
    return out
def prediction(sess,f,x,ch):
    a=np.ascontiguousarray(f[None,...,:ch].transpose(0,3,1,2));b=np.ascontiguousarray(x[None].transpose(0,3,1,2))
    y=sess.run(['corrected_rgb'],{'features':a,'source_rgb':b})[0][0].transpose(1,2,0)
    expect(y.shape==x.shape and np.isfinite(y).all(),'invalid model result')
    return y
def reuse(sess,z,f,history,ch,interval,threshold):
    x=z['input'];outputs=[];cache=None;calls=0;last=0;fractions=[]
    for i in range(len(x)):
        if i and cache is not None:
            yy,xx,_=warp_indices(z['motion'][i]);m=history[i]&np.isfinite(cache[yy,xx]).all(-1)&(np.max(np.abs(x[i]-x[i-1,yy,xx]),-1)<=threshold)
        else:m=np.zeros(x[i].shape[:2],bool)
        # Recompute the whole frame when too much of it has changed. No oracle
        # object IDs, teacher output or future frame is used in this decision.
        if i==0 or i-last>=interval or m.mean()<.85:
            y=prediction(sess,f[i],x[i],ch);calls+=1;last=i;fractions.append(0.)
        else:
            y=np.clip(x[i]+np.where(m[...,None],cache[yy,xx],0),0,1);fractions.append(float(m.mean()))
        cache=y-x[i];outputs.append(y)
    return np.stack(outputs),calls,fractions
def evaluate(root,replay_dir,factory,out,ref_dir=None):
    import onnxruntime as ort
    m=validate(root);check_replay(root,replay_dir)
    fr=json.loads((factory/'frozen'/'frozen.json').read_text());ex=json.loads((factory/'exported'/'export-report.json').read_text())
    expect(fr['dataset_sha256']==sha(root/'dataset.json') and fr['runtime_approved'] is False,'model dataset mismatch')
    ref,reference=import_output(root,replay_dir,ref_dir) if ref_dir else (None,{})
    out.mkdir(parents=True,exist_ok=False);models={}
    opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    for name in ('rgb_control','scene_compact','scene_context','scene_teacher'):
        p=factory/'exported'/(name+'.onnx');expect(sha(p)==ex['models'][name]['onnx_sha256'],'ONNX hash')
        models[name]=ort.InferenceSession(str(p),sess_options=opts,providers=['CPUExecutionProvider'])
    rows={};validation={}
    configs=[(2,.025),(2,.05),(2,.10),(3,.05),(3,.10)]
    for c in m['clips']:
        if c['split']!='validation':continue
        with np.load(root/c['file'],allow_pickle=False) as z:
            f,h=feat(z);base,_,_=reuse(models['scene_compact'],z,f,h,11,1,0);b=metrics(base,z)
            for interval,threshold in configs:
                y,n,frac=reuse(models['scene_compact'],z,f,h,11,interval,threshold);a=metrics(y,z)
                validation.setdefault((interval,threshold),[]).append({'clip':c['clip_id'],'calls':n,'frames':len(y),'mae_increase':a['mae']-b['mae'],'temporal_increase':a['temporal_residual_mae']-b['temporal_residual_mae'],'reuse_fraction':frac})
    eligible=[k for k,v in validation.items() if all(a['mae_increase']<=.0005 and a['temporal_increase']<=.0005 for a in v) and sum(a['calls'] for a in v)<sum(a['frames'] for a in v)]
    chosen=min(eligible,key=lambda k:(sum(a['calls'] for a in validation[k]),max(a['mae_increase'] for a in validation[k]),k)) if eligible else (1,0)
    # Freeze before touching held-out scenes.
    dump(out/'selection.json',{'selected_interval':chosen[0],'selected_threshold':chosen[1],'validation':[{'interval':k[0],'threshold':k[1],'rows':v} for k,v in validation.items()],'runtime_approved':False})
    for c in m['clips']:
        if c['split']!='test':continue
        with np.load(root/c['file'],allow_pickle=False) as z:
            f,h=feat(z);r=reference.get(c['clip_id']);x=z['input'];rows[c['clip_id']]={'identity':metrics(x,z,r),'models':{}}
            for name,sess in models.items():
                ch=fr['models'][name]['spec'][0]
                y,n,_=reuse(sess,z,f,h,ch,1,0);rows[c['clip_id']]['models'][name]=metrics(y,z,r)
            y,n,frac=reuse(models['scene_compact'],z,f,h,11,*chosen);a=metrics(y,z,r);b=rows[c['clip_id']]['models']['scene_compact']
            rows[c['clip_id']]['reuse']={**a,'calls':n,'frames':len(y),'reuse_fraction':frac,'mae_increase':a['mae']-b['mae'],'temporal_increase':a['temporal_residual_mae']-b['temporal_residual_mae']}
    report={'schema':1,'replay_sha256':sha(replay_dir/'replay.json'),'reference_kind':ref['kind'] if ref else None,'reference_provenance':ref if ref else None,'external_reference_executed':False,'selected_interval':chosen[0],'selected_threshold':chosen[1],'blind':rows,'runtime_approved':False,'timing_claim':False}
    dump(out/'report.json',report);print('reference_replay_json='+json.dumps(report,allow_nan=False),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser();sub=a.add_subparsers(dest='command',required=True)
    for mode,names in [('export',('dataset','replay')),('control',('dataset','replay','out')),('evaluate',('dataset','replay','factory','out'))]:
        s=sub.add_parser(mode)
        for n in names:s.add_argument(n,type=Path)
        if mode=='evaluate':s.add_argument('--reference',type=Path)
    x=a.parse_args()
    if x.command=='export':replay(x.dataset,x.replay)
    elif x.command=='control':control(x.dataset,x.replay,x.out)
    else:evaluate(x.dataset,x.replay,x.factory,x.out,x.reference)
