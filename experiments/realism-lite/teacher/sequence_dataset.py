"""Versioned sequence contract. Pre-UI synthetic frames only; no runtime claim.
Geometry masks and object IDs supervise visibility, never model inputs.
Motion uses backward current-to-previous pixel displacement; invalid history
must be zero. All source/target EXRs are checked by existing prepare_tensors.
"""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from prepare_tensors import convert
SCHEMA='deckbild-neural-sequence-v1'
CHANNELS=('rgb.r','rgb.g','rgb.b','depth.log','normal.x','normal.y','normal.z','motion.x','motion.y','previous.r','previous.g','previous.b','history.valid','geometry.valid')
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def warp_indices(motion):
    h,w,_=motion.shape
    yy,xx=np.indices((h,w))
    # v1 corpus contains exact integer-pixel rigid movement, not fractional flow.
    if not np.isfinite(motion).all() or not np.array_equal(motion,np.rint(motion)):raise ValueError('noninteger or invalid motion')
    x=xx+motion[...,0].astype('i4');y=yy+motion[...,1].astype('i4')
    inside=(x>=0)&(x<w)&(y>=0)&(y<h)
    return np.clip(y,0,h-1),np.clip(x,0,w-1),inside
def backward_flow(cur,prev,ids):
    camera=np.asarray(cur['camera_xy_pixels'])-np.asarray(prev['camera_xy_pixels'])
    world=np.broadcast_to(camera,(*ids.shape,2)).copy()
    for k,v in cur['object_xy_pixels'].items():
        delta=np.asarray(v)-np.asarray(prev['object_xy_pixels'][k]);world[ids==int(k)]-=delta
    world[...,1]*=-1
    return world.astype('f4')
def history_mask(depth,valid,ids,prev_depth,prev_valid,prev_ids,motion):
    y,x,inside=warp_indices(motion)
    # Exact orthographic z is stable for XY-only translations; depth+ID
    # conservative nearest-pixel check discards occlusion and disocclusion.
    return inside&valid&prev_valid[y,x]&(ids==prev_ids[y,x])&np.isclose(depth,prev_depth[y,x],rtol=1e-4,atol=2e-3)
def features(rgb,depth,normal,valid,motion,history,prev_rgb):
    y,x,_=warp_indices(motion)
    previous=np.where(history[...,None],prev_rgb[y,x],0)
    h,w=depth.shape
    return np.concatenate([rgb,np.log1p(np.where(valid,depth,0))[...,None]/4,normal,motion/np.array([w,h],dtype='f4'),previous,history[...,None],valid[...,None]],axis=-1).astype('f4')
def build(raw,out,partial=False):
    out.mkdir(parents=True,exist_ok=False);clips=[]
    for source in sorted(raw.glob('*/sequence.json')):
        m=json.loads(source.read_text());assert m['schema']==1 and m['license']=='CC0-1.0' and m['split'] in ('train','validation','test')
        frames=[];arrays=[];prev=None;prevmeta=None
        h,w=m['height'],m['width']
        for i,meta in enumerate(m['frames']):
            assert meta['frame']==i and meta['reset']==(i==0) and meta['directory']==f'frame-{i:03d}'
            pair=source.parent/meta['directory'];pair_manifest=pair/'manifest.json'
            record=json.loads(pair_manifest.read_text());assert record['split']==m['split'] and record['width']==w and record['height']==h
            p=out/(m['clip_id']+f'-{i}.pair.npz');convert(pair_manifest,p)
            with np.load(p,allow_pickle=False) as z:d={k:z[k] for k in ('input','target','depth','normal','valid','object_index')}
            p.unlink()
            if prev is None:flow=np.zeros((h,w,2),'f4');history=np.zeros((h,w),'?');prev_rgb=np.zeros((h,w,3),'f4')
            else:
                flow=backward_flow(meta,prevmeta,d['object_index']);history=history_mask(d['depth'],d['valid'],d['object_index'],prev['depth'],prev['valid'],prev['object_index'],flow);prev_rgb=prev['input']
                if not history.any() or history.all() or not np.any(flow[history]!=0):raise ValueError('sequence lacks motion/visibility change')
            flow=np.where(d['valid'][...,None],flow,0).astype('f4')
            f=features(d['input'],d['depth'],d['normal'],d['valid'],flow,history,prev_rgb)
            assert f.shape==(h,w,len(CHANNELS)) and np.isfinite(f).all() and np.all(f[...,9:12][~history]==0)
            arrays.append({'features':f,'input':d['input'],'target':d['target'],'depth':d['depth'],'normal':d['normal'],'motion':flow,'history':history,'geometry':d['valid'],'object_index':d['object_index']})
            frames.append({'frame':i,'reset':i==0,'source_manifest_sha256':sha(pair_manifest),'valid_history_pixels':int(history.sum()),'invalid_history_pixels':int((~history).sum())})
            prev=d;prevmeta=meta
        name=m['clip_id']+'.npz';p=out/name
        np.savez_compressed(p,**{k:np.stack([v[k] for v in arrays]) for k in arrays[0]})
        clips.append({'clip_id':m['clip_id'],'family':m['family'],'seed':m['seed'],'split':m['split'],'file':name,'sha256':sha(p),'frames':frames,'license':m['license'],'shape':[len(frames),h,w]})
    manifest={'schema':SCHEMA,'encoding':'fixed shoulder + sRGB; source and target same transform','depth':'orthographic camera distance, meters (synthetic units)','motion':'backward pixels, x right y down, integer v1','stage':'synthetic pre-UI','channels':CHANNELS,'runtime_approved':False,'clips':clips}
    (out/'dataset.json').write_text(json.dumps(manifest,indent=2,allow_nan=False)+'\n')
    validate(out,partial=partial);print('sequence_dataset_json='+json.dumps(manifest,allow_nan=False))
def validate(root,partial=False):
    m=json.loads((root/'dataset.json').read_text())
    assert m['schema']==SCHEMA and m['runtime_approved'] is False and tuple(m['channels'])==CHANNELS
    clips=m['clips'];assert clips
    if not partial:assert {c['split'] for c in clips}=={'train','validation','test'}
    for key in ('clip_id','seed','sha256'):assert len({c[key] for c in clips})==len(clips),'duplicate '+key
    groups={}
    for c in clips:
        assert groups.setdefault(c['family'],c['split'])==c['split'],'family split leakage'
    for c in clips:
        assert c['file']==c['clip_id']+'.npz' and '/' not in c['file'] and '\\' not in c['file']
        p=root/c['file'];assert sha(p)==c['sha256']
        with np.load(p,allow_pickle=False) as z:
            t,h,w=c['shape'];assert t>=3
            expected={'features':(t,h,w,len(CHANNELS)),'input':(t,h,w,3),'target':(t,h,w,3),'depth':(t,h,w),'normal':(t,h,w,3),'motion':(t,h,w,2),'history':(t,h,w),'geometry':(t,h,w),'object_index':(t,h,w)}
            assert set(z.files)==set(expected)
            for k,shape in expected.items():assert z[k].shape==shape and np.isfinite(z[k]).all(),k
            assert not z['history'][0].any() and not z['motion'][0].any()
            assert np.array_equal(z['features'][...,12],z['history']) and np.array_equal(z['features'][...,13],z['geometry'])
            assert np.all(z['features'][...,9:12][~z['history']]==0)
            for i in range(1,t):
                mask=history_mask(z['depth'][i],z['geometry'][i],z['object_index'][i],z['depth'][i-1],z['geometry'][i-1],z['object_index'][i-1],z['motion'][i])
                assert np.array_equal(mask,z['history'][i])
                f=features(z['input'][i],z['depth'][i],z['normal'][i],z['geometry'][i],z['motion'][i],mask,z['input'][i-1])
                stored=z['features'][i]
                # Different CPU SIMD implementations of log1p can differ by one
                # float32 ULP. Only that transcendental channel gets tolerance;
                # stored bytes, motion, masks, RGB and normal remain exact.
                np.testing.assert_array_equal(f[...,:3],stored[...,:3])
                np.testing.assert_allclose(f[...,3],stored[...,3],rtol=0,atol=1.2e-7)
                np.testing.assert_array_equal(f[...,4:],stored[...,4:])
    return m
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('raw',type=Path);p.add_argument('out',type=Path);p.add_argument('--partial',action='store_true');a=p.parse_args();build(a.raw,a.out,a.partial)
