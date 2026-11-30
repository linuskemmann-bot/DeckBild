"""Convert verified Blender render pairs to aligned, lossless training tensors."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np


def proxy(rgb):
    """Fixed shared SDR proxy: soft shoulder in linear light, then sRGB."""
    v = np.maximum(np.asarray(rgb, dtype=np.float32), 0)
    v = np.minimum(v, .75) + .25 * (-np.expm1(-4 * np.maximum(v - .75, 0)))
    return np.where(v <= .0031308, 12.92 * v, 1.055 * np.power(v, 1/2.4) - .055).astype(np.float32)


def prepare(a, b, shape):
    h, w = shape
    for p in (a, b):
        for name, dims in [('rgb', (h,w,3)), ('depth', (h,w)), ('normal', (h,w,3)), ('index', (h,w))]:
            if np.asarray(p[name]).shape != dims:
                raise ValueError('bad pass shape: '+name)
        for name in ('rgb', 'normal', 'index'):
            if not np.isfinite(p[name]).all(): raise ValueError('nonfinite '+name)
    valid = np.isfinite(a['depth']) & (a['depth'] > 0) & (a['depth'] < 1e9) & (np.linalg.norm(a['normal'],axis=-1) > .5)
    valid_b = np.isfinite(b['depth']) & (b['depth'] > 0) & (b['depth'] < 1e9) & (np.linalg.norm(b['normal'],axis=-1) > .5)
    if not valid.any() or not np.array_equal(valid, valid_b): raise ValueError('empty or inconsistent geometry mask')
    if not np.allclose(a['depth'][valid],b['depth'][valid],atol=1e-4,rtol=1e-4): raise ValueError('depth mismatch')
    if not np.allclose(a['normal'][valid],b['normal'][valid],atol=1e-3,rtol=1e-3):
        av,bv=a['normal'][valid],b['normal'][valid]
        bad=~np.isclose(av,bv,atol=1e-3,rtol=1e-3).all(axis=1)
        raise ValueError(f'normal mismatch: {bad.sum()}/{len(bad)} geometry pixels; max component delta {np.abs(av-bv).max():.6g}')
    if not np.array_equal(a['index'],b['index']): raise ValueError('object index mismatch')
    if np.any(a['index']<0) or not np.allclose(a['index'],np.round(a['index'])): raise ValueError('invalid object index')
    x,y=proxy(a['rgb']),proxy(b['rgb'])
    residual=y-x
    if np.max(np.abs(residual)) < 1e-5: raise ValueError('no useful color difference')
    return {'input':x,'target':y,'residual':residual,'valid':valid,'depth':np.where(valid,a['depth'],0).astype(np.float32),'normal':np.where(valid[...,None],a['normal'],0).astype(np.float32),'object_index':a['index'].astype(np.int32)}


def read_exr(path, layer):
    import OpenEXR
    import Imath
    f=OpenEXR.InputFile(str(path))
    try:
        hdr=f.header(); dw=hdr['dataWindow']; display=hdr['displayWindow']
        if (dw.min.x,dw.min.y,dw.max.x,dw.max.y)!=(display.min.x,display.min.y,display.max.x,display.max.y): raise ValueError('cropped EXR refused')
        if (dw.min.x,dw.min.y)!=(0,0): raise ValueError('nonzero EXR origin refused')
        h,w=dw.max.y+1,dw.max.x+1
        pt=Imath.PixelType(Imath.PixelType.FLOAT)
        def channel(suffix):
            key=layer+'.'+suffix
            if key not in hdr['channels']: raise ValueError('missing channel '+key)
            if hdr['channels'][key].xSampling != 1 or hdr['channels'][key].ySampling != 1: raise ValueError('subsampled EXR channel '+key)
            return np.frombuffer(f.channel(key,pt),dtype=np.float32).reshape(h,w).copy()
        return {'rgb':np.stack([channel('Combined.'+c) for c in 'RGB'],-1),'depth':channel('Depth.Z'),'normal':np.stack([channel('Normal.'+c) for c in 'XYZ'],-1),'index':channel('IndexOB.X')}
    finally: f.close()


def convert(manifest, output, layer='ViewLayer'):
    record=json.loads(manifest.read_text())
    if record.get('schema')!=1 or record.get('encoding')!='scene-linear multilayer EXR': raise ValueError('unexpected manifest')
    if record.get('split') not in ('train','validation','test') or not record.get('asset_id'): raise ValueError('missing split or asset ID')
    if record.get('license') not in ('CC0-1.0','CC-BY-3.0','CC-BY-4.0') or not record.get('credit') or not str(record.get('source_url','')).startswith('https://'): raise ValueError('missing asset provenance')
    h,w=record['height'],record['width']
    if not (isinstance(h,int) and isinstance(w,int) and 64<=h<=1080 and 64<=w<=1920): raise ValueError('invalid dimensions')
    passes=[]
    for name in ('input','target'):
        info=record['files'][name]
        if info['file']!=name+'.exr': raise ValueError('invalid file name')
        p=manifest.parent/info['file']
        with p.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
        if p.stat().st_size!=info['bytes'] or digest!=info['sha256']: raise ValueError('file integrity mismatch')
        passes.append(read_exr(p,layer))
    result=prepare(*passes,(h,w))
    result['metadata']=np.array(json.dumps({'asset_id':record['asset_id'],'split':record['split'],'source':record,'layer':layer,'proxy':'fixed shoulder + sRGB; shared input/target mapping'}))
    with output.open('xb') as f: np.savez_compressed(f,**result)
    return {'shape':[h,w,3],'geometry_pixels':int(result['valid'].sum()),'mae':float(np.abs(result['residual']).mean()),'geometry_mae':float(np.abs(result['residual'][result['valid']]).mean()),'background_mae':float(np.abs(result['residual'][~result['valid']]).mean()) if (~result['valid']).any() else None}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('manifest',type=Path);p.add_argument('output',type=Path);p.add_argument('--layer',default='ViewLayer');a=p.parse_args()
    print(json.dumps(convert(a.manifest,a.output,a.layer),indent=2))
