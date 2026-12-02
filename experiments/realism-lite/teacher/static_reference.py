"""Independent still-image comparison, not a temporal/reference-provider claim.
No provider executable is downloaded or run in CI. The external operator must
supply a legally usable binary on suitable hardware and its execution receipt.
The input packet contains no teacher data or model weights.
"""
import argparse,json,re,runpy
from pathlib import Path
import numpy as np
from PIL import Image
from prepare_tensors import proxy,convert
from sequence_dataset import validate,sha
from reference_replay import expect,dump
SCHEMA='deckbild-static-reference-v1'
PROVIDERS={'nvidia_dll_via_unofficial_client','community_amd','identity_control'}
def quantize(x):
    expect(np.isfinite(x).all() and (x>=0).all() and (x<=1.000001).all(),'invalid display pixels')
    return np.rint(np.clip(x,0,1)*255).astype('u1')
def png(p,x):Image.fromarray(x,'RGB').save(p,format='PNG')
def read_png(p,shape):
    with Image.open(p) as im:
        expect(im.format=='PNG' and im.mode in ('RGB','RGBA') and im.size==(shape[1],shape[0]),'output format/shape')
        a=np.array(im)
    if a.shape[-1]==4:
        expect(np.all(a[...,3]==255),'nonopaque output');a=a[...,:3]
    expect(a.dtype==np.uint8 and a.shape==tuple(shape),'8-bit RGB output required')
    return a
def case(name,source,target,depth,geometry,ids,credit):
    expect(re.fullmatch('[a-z0-9-]+',name) is not None,'case name')
    expect(source.shape==target.shape and source.shape[-1]==3 and source.ndim==3,'source/target shape')
    return dict(name=name,source=source,target=target,depth=depth,geometry=geometry,ids=ids,credit=credit)
def cases(dataset,extra=None):
    m=validate(dataset);rows=[]
    for c in m['clips']:
        if c['split']!='test':continue
        with np.load(dataset/c['file'],allow_pickle=False) as z:
            for i in range(len(z['input'])):
                rows.append(case(c['clip_id']+f'-{i:03d}',z['input'][i],z['target'][i],z['depth'][i],z['geometry'][i],z['object_index'][i],'DeckBild original CC0'))
    if extra:
        for i,path in enumerate(sorted(extra.glob('**/manifest.json'))):
            m=json.loads(path.read_text());expect(m['split']=='test','not evaluation only')
            dest=extra/(f'converted-{i}.npz');convert(path,dest)
            with np.load(dest,allow_pickle=False) as z:
                rows.append(case('perspective-'+str(i).zfill(3),z['input'],z['target'],z['depth'],z['valid'],z['object_index'],m['credit']+' | '+m['source_url']+' | '+m['license']))
            dest.unlink()
    expect(len({c['name'] for c in rows})==len(rows),'duplicate cases')
    return rows
def make_packet(rows,packet,local):
    packet.mkdir(parents=True,exist_ok=False);local.mkdir(parents=True,exist_ok=False)
    manifest=[];truth=[]
    for c in rows:
        n=c['name'];x=quantize(c['source']);p=packet/(n+'.png');png(p,x)
        expect(np.array_equal(read_png(p,x.shape),x),'PNG roundtrip')
        manifest.append({'id':n,'file':p.name,'sha256':sha(p),'shape':list(x.shape),'credit':c['credit'],'reset':True})
        t=local/(n+'.npz');np.savez_compressed(t,target=c['target'],source_float=c['source'],depth=c['depth'],geometry=c['geometry'],ids=c['ids'])
        truth.append({'id':n,'file':t.name,'sha256':sha(t)})
    dump(packet/'packet.json',{'schema':SCHEMA,'encoding':'RGB8 display proxy, fixed shoulder and sRGB, no HDR','mode':'independent_still_reset','native_provider_input':False,'frames':manifest})
    dump(local/'truth.json',{'packet_sha256':sha(packet/'packet.json'),'frames':truth})
def verify(packet,local=None):
    m=json.loads((packet/'packet.json').read_text())
    expect(m['schema']==SCHEMA and m['mode']=='independent_still_reset','wrong protocol')
    expect(m['encoding']=='RGB8 display proxy, fixed shoulder and sRGB, no HDR','wrong encoding')
    seen=set()
    for c in m['frames']:
        n=c['id'];expect(re.fullmatch('[a-z0-9-]+',n) is not None and n not in seen and c['file']==n+'.png' and c['reset'] is True,'case identity');seen.add(n)
        p=packet/c['file'];expect(sha(p)==c['sha256'],'input hash');read_png(p,c['shape'])
    expect(len(seen)>0,'empty packet')
    if local:
        t=json.loads((local/'truth.json').read_text())
        expect(t['packet_sha256']==sha(packet/'packet.json') and len(t['frames'])==len(m['frames']),'truth identity')
        for c,r in zip(m['frames'],t['frames']):
            expect(c['id']==r['id'] and r['file']==c['id']+'.npz' and sha(local/r['file'])==r['sha256'],'truth hash')
    return m
def control(packet,out):
    import shutil
    m=verify(packet);out.mkdir(parents=True,exist_ok=False);frames=[]
    for c in m['frames']:
        p=out/c['file'];shutil.copyfile(packet/c['file'],p)
        frames.append({'id':c['id'],'file':p.name,'input_sha256':c['sha256'],'output_sha256':sha(p),'reset':True})
    dump(out/'receipt.json',{'provider':'identity_control','implementation':'identity, NOT DLSS','commit':'local control','runtime_sha256':sha(Path(__file__)),'client_sha256':sha(Path(__file__)),'hardware':'CPU','driver':'none','settings':'identity','license_basis':'original inputs and attributed rendered images','packet_sha256':sha(packet/'packet.json'),'mode':'independent_still_reset','encoding':m['encoding'],'frames':frames})
def read_receipt(packet,out):
    m=verify(packet);r=json.loads((out/'receipt.json').read_text())
    expect(r['provider'] in PROVIDERS and r['packet_sha256']==sha(packet/'packet.json') and r['mode']==m['mode'] and r['encoding']==m['encoding'],'receipt mismatch')
    for k in ('implementation','commit','hardware','driver','settings','license_basis'):
        expect(isinstance(r.get(k),str) and bool(r[k].strip()),'missing '+k)
    for k in ('runtime_sha256','client_sha256'):expect(re.fullmatch('[a-f0-9]{64}',r.get(k,'')) is not None,'missing hash '+k)
    expect(len(r['frames'])==len(m['frames']),'missing frame')
    images={}
    for c,f in zip(m['frames'],r['frames']):
        expect(f['id']==c['id'] and f['file']==c['file'] and f['input_sha256']==c['sha256'] and f['reset'] is True,'frame alignment')
        p=out/f['file'];expect(sha(p)==f['output_sha256'],'output hash');images[c['id']]=read_png(p,c['shape']).astype('f4')/255
    return r,images
def evaluate(packet,local,factory,external,out):
    import onnxruntime as ort
    m=verify(packet,local);receipt,reference=read_receipt(packet,external)
    fr=json.loads((factory/'frozen'/'frozen.json').read_text());ex=json.loads((factory/'exported'/'export-report.json').read_text())
    expect(fr['runtime_approved'] is False,'unexpected model approval')
    opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    models={}
    for name in ('rgb_control','scene_compact','scene_context','scene_teacher'):
        p=factory/'exported'/(name+'.onnx');expect(sha(p)==ex['models'][name]['onnx_sha256'],'model hash')
        models[name]=ort.InferenceSession(str(p),sess_options=opts,providers=['CPUExecutionProvider'])
    out.mkdir(parents=True,exist_ok=False);rows=[]
    for c in m['frames']:
        name=c['id'];x=read_png(packet/c['file'],c['shape']).astype('f4')/255
        with np.load(local/(name+'.npz'),allow_pickle=False) as z:
            target=z['target'];depth=z['depth'];g=z['geometry'];source=z['source_float'];ids=z['ids']
        ref=reference[name];f=np.zeros((*x.shape[:2],11),'f4');f[...,:3]=x;f[...,3]=np.log1p(np.where(g,depth,0))/4;f[...,10]=g
        def metrics(y):
            return {'mae':float(np.abs(y-target).mean()),'reference_mae':float(np.abs(y-ref).mean()),'geometry_mae':float(np.abs(y-target)[g].mean()) if g.any() else None,'object_mae':{str(int(i)):float(np.abs(y-target)[ids==i].mean()) for i in np.unique(ids) if i>0}}
        rr={'id':name,'input_quantization_max':float(np.abs(x-source).max()),'identity':metrics(x),'reference':metrics(ref),'models':{}}
        for n,s in models.items():
            ch=fr['models'][n]['spec'][0];a=np.ascontiguousarray(f[None,...,:ch].transpose(0,3,1,2));b=np.ascontiguousarray(x[None].transpose(0,3,1,2))
            y=s.run(['corrected_rgb'],{'features':a,'source_rgb':b})[0][0].transpose(1,2,0)
            expect(y.shape==x.shape and np.isfinite(y).all(),'bad output')
            rr['models'][n]=metrics(y)
            if name in (m['frames'][0]['id'],m['frames'][-1]['id']):
                png(out/(name+'-'+n+'.png'),quantize(y))
        rows.append(rr)
    result={'schema':1,'packet_sha256':sha(packet/'packet.json'),'provider':receipt['provider'],'external_reference_imported':receipt['provider']!='identity_control','external_reference_executed_by_tool':False,'provider_provenance_declared_not_attested':True,'mode':m['mode'],'same_rgb8_input':True,'scene_models_receive_extra_depth_and_validity':True,'temporal_comparison':False,'runtime_approved':False,'rows':rows}
    dump(out/'report.json',result)
    print('static_reference_json='+json.dumps(result,allow_nan=False),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser();sub=a.add_subparsers(dest='command',required=True)
    s=sub.add_parser('export');s.add_argument('dataset',type=Path);s.add_argument('packet',type=Path);s.add_argument('local',type=Path);s.add_argument('--extra',type=Path)
    s=sub.add_parser('control');s.add_argument('packet',type=Path);s.add_argument('out',type=Path)
    s=sub.add_parser('evaluate')
    for n in ('packet','local','factory','external','out'):s.add_argument(n,type=Path)
    x=a.parse_args()
    if x.command=='export':make_packet(cases(x.dataset,x.extra),x.packet,x.local)
    elif x.command=='control':control(x.packet,x.out)
    else:evaluate(x.packet,x.local,x.factory,x.external,x.out)
