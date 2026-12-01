"""Local-only alignment metric for legitimate same-frame NR reference triples.
No network, no inference, no upload. Reject unverified source/format/extent.
Can also evaluate labelled synthetic fixtures, never mislabel them as NR.
"""
import argparse,hashlib,json,re
from pathlib import Path
import numpy as np
from PIL import Image
NR_SHA='2bc19bc09a7b89dd44f73e2ac0108fcc586e2154bdd0830f242f4f040e28789f'
LUMA=np.array([.2126,.7152,.0722],'f4')
def file(root,record):
    if set(record)!={'name','sha256'}:raise ValueError('bad file record')
    name=record['name']
    if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,120}\.png',name):raise ValueError('bad filename')
    p=root/name
    if p.is_symlink() or not p.is_file() or p.stat().st_size>64*1024*1024:raise ValueError('unsafe image')
    if hashlib.sha256(p.read_bytes()).hexdigest()!=record['sha256']:raise ValueError('image digest mismatch')
    with Image.open(p) as im:
        if im.format!='PNG' or im.mode!='RGB' or not (64<=im.width<=3840 and 64<=im.height<=2160):raise ValueError('unsupported image')
        # Explicit SDR encoded inputs only. No ICC conversion or implicit resize.
        if im.info.get('icc_profile') or im.info.get('gamma') not in (None,.45455):raise ValueError('unverified color conversion')
        return np.asarray(im,dtype='f4')/255.
def metrics(x,y,z):
    if not (x.shape==y.shape==z.shape):raise ValueError('image extent mismatch')
    if not all(np.isfinite(v).all() and v.min()>=0 and v.max()<=1 for v in (x,y,z)):raise ValueError('invalid pixels')
    ref=y-x;edit=z-x;diff=z-y
    denom=float(np.sum(ref.astype('f8')**2))
    if denom<=1e-8:raise ValueError('reference has no measurable edit')
    ed=float(np.sum(edit.astype('f8')**2));dot=float(np.sum(edit.astype('f8')*ref))
    lx=x@LUMA;ly=y@LUMA;lz=z@LUMA
    def grad(a,b):return float((np.abs(np.diff(a,axis=0)-np.diff(b,axis=0)).mean()+np.abs(np.diff(a,axis=1)-np.diff(b,axis=1)).mean())/2)
    # Tone is evaluated on actual local averages, structure on native gradients.
    h,w=lx.shape;hh=h//8*8;ww=w//8*8
    tone=lambda a:a[:hh,:ww].reshape(hh//8,8,ww//8,8).mean((1,3))
    identity=float(np.abs(ref).mean());err=float(np.abs(diff).mean())
    return {'identity_rgb_mae':identity,'candidate_rgb_mae':err,
        'rgb_error_reduction':1-err/max(identity,1e-12),
        'tone_identity_mae':float(np.abs(tone(lx)-tone(ly)).mean()),'tone_candidate_mae':float(np.abs(tone(lz)-tone(ly)).mean()),
        'structure_identity_mae':grad(lx,ly),'structure_candidate_mae':grad(lz,ly),
        'edit_projection':dot/denom,'edit_direction_cosine':dot/max(np.sqrt(denom*ed),1e-12),
        'candidate_edit_rms':float(np.sqrt(np.mean(edit**2))),'reference_edit_rms':float(np.sqrt(np.mean(ref**2))),
        'candidate_error_p99':float(np.quantile(np.abs(diff),.99))}
def evaluate(root,manifest):
    m=json.loads(manifest.read_text())
    if m.get('schema')!=1 or m.get('encoding')!='sRGB8' or m.get('same_frame_verified') is not True:raise ValueError('alignment and encoding must be attested')
    source=m.get('reference_kind')
    if source=='original_nr':
        if m.get('dll_sha256')!=NR_SHA or m.get('authorized_local_comparison') is not True:raise PermissionError('original NR identity and authorized local comparison required')
    elif source!='synthetic_fixture':raise ValueError('unsupported reference source')
    pairs=m.get('pairs')
    if not isinstance(pairs,list) or not 1<=len(pairs)<=128:raise ValueError('invalid pair list')
    seen=set();rows=[];split_families={}
    for p in pairs:
        sid=p.get('scene_id');family=p.get('asset_family');split=p.get('split')
        if not all(isinstance(s,str) and re.fullmatch(r'[A-Za-z0-9._-]{1,100}',s) for s in (sid,family)) or split not in ('development','holdout'):raise ValueError('invalid scene or split')
        if sid in seen:raise ValueError('duplicate scene')
        seen.add(sid)
        if family in split_families and split_families[family]!=split:raise ValueError('asset family crosses development/holdout')
        split_families[family]=split
        x,y,z=[file(root,p[n]) for n in ('source','reference','candidate')]
        rows.append({'scene_id':sid,'asset_family':family,'split':split,'metrics':metrics(x,y,z)})
    return {'reference_kind':source,'provenance_attested_not_independently_proven':source=='original_nr','actual_nr_comparison':source=='original_nr','scene_count':len(rows),'holdout_count':sum(r['split']=='holdout' for r in rows),'rows':rows,'runtime_approved':False,'limitations':'Pixel metrics do not establish perceptual equivalence, correct motion, actual hardware performance or legal permission. Same-frame provenance supplied by operator.'}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('manifest',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    r=evaluate(a.manifest.parent,a.manifest)
    with a.output.open('x') as f:json.dump(r,f,indent=2,allow_nan=False)
    print(json.dumps(r,allow_nan=False))
