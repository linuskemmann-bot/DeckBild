"""Compare actual D3D12 RGBA8 copyback for old shipped SDR and frozen RGB model.
A successful CI means metrics were produced, not that quality was approved."""
import argparse,runpy,zipfile,json,hashlib
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
R=runpy.run_path(str(HERE/'../teacher/rgb-environment-student.py'));V=R['V']
P=runpy.run_path(str(HERE/'../teacher/nr-pyramid-student.py'))
O=runpy.run_path(str(HERE/'../teacher/nr-residual-student.py'))
def unique(z,name):
    hits=[k for k in z.namelist() if k==name or k.endswith('/'+name)];assert len(hits)==1,(name,hits)
    return z.read(hits[0])
def load_model(base):
    with zipfile.ZipFile(base) as z:
        pkg=json.loads(unique(z,'rgb_texture_guard.json'))
    assert pkg['sha256']=='639ca9b26261cfb9b8f6e24f9f4154f39490c93ef364b81ace1df2ac5088e5ca'
    return V['unpack'](pkg),pkg
def cases(scenes):
    ds=[V['load'](p,p.parent.name) for p in sorted(scenes.glob('*/pair.npz'))]
    assert len(ds)==2 and all(d['meta']['split']=='test' for d in ds)
    return [(d['name']+'-'+n,x) for i,d in enumerate(ds) for n,x in [('clean',d),('overlay',O['overlay'](d,11200+i))]]
def prepare(base,scenes,out):
    out.mkdir(parents=True,exist_ok=False);_,pkg=load_model(base)
    (out.parent/'rgb_texture_guard.json').write_text(json.dumps(pkg,indent=2))
    for i,(name,d) in enumerate(cases(scenes)):
        x=np.uint8(np.clip(d['x'],0,1)*255+.5);rgba=np.concatenate([x,np.full((len(x),1),191,'u1')],1)
        rgba.tofile(out/f'source-{i}.rgba8')
def reconstruction(d,low,raw,soft=True):
    """Independent NumPy composition using explicit intermediate textures."""
    h,w=V['shape'](d);x=d['x'];ids,ws=V['M']['links'](h,w,*low.shape[:2])
    colors=low.reshape(-1,3)[ids];r=raw.reshape(-1,4)[ids]
    bil=(ws[...,None]*colors).sum(1);diff=x-bil;dist=(diff**2).sum(1)
    weights=ws*np.exp(-np.sum((x[:,None]-colors)**2,axis=-1)/.0128)
    total=weights.sum(1)
    guided=weights/np.maximum(total[:,None],1e-8)*np.clip(total[:,None]/.25,0,1)
    t=np.clip((dist-.0020)/.0010,0,1) if soft else (dist>.0025).astype('f4')
    if soft:t=t*t*(3-2*t)
    coef=ws*(1-t[:,None])+guided*t[:,None]
    im=x.reshape(h,w,3);pad=np.pad(im,((1,1),(1,1),(0,0)),mode='edge')
    local=np.maximum.reduce([np.max(np.abs(pad[j:j+h,k:k+w]-im),2) for j in range(3) for k in range(3)]).ravel()
    gate=np.clip((local-.004)/.024,0,1)*np.clip((.38-local)/.18,0,1)
    mix=(coef[...,None]*r).sum(1)
    high=np.clip(diff,-.12,.12)*np.clip(1-dist[:,None]/.06,0,1)
    return np.clip(x+(mix[:,:3]+mix[:,3,None]*high)*gate[:,None],0,1),dist,gate
def infer(low,p):
    features=V['M']['patch'](low)
    raw=np.maximum(features@p[0]+p[1],0)@p[4]+p[5]
    limits=np.array([.1,.1,.1,.25],'f4')
    return np.clip(raw,-limits,limits).astype('f2').astype('f4').reshape(*low.shape[:2],4)
def codes(x):return np.uint8(np.clip(x,0,1)*255+.5)
def error_stats(a,b):
    e=np.abs(a.astype('f4')-b.astype('f4'))
    return {'max':float(e.max()),'p99':float(np.quantile(e,.99)),'mean':float(e.mean()),'nonzero':int(np.count_nonzero(e))}
def verify(base,scenes,out):
    p,_=load_model(base);r={'cases':{},'runtime_approved':False,'target':'Blender synthetic appearance, not DLSS reference'}
    for i,(name,d) in enumerate(cases(scenes)):
        src=np.fromfile(out/f'source-{i}.rgba8','u1').reshape(-1,4)
        d={**d,'x':src[:,:3].astype('f4')/255}
        a=R['prepare'](d,True);old=R['predict'](a,p)
        h,w=V['shape'](d);shape=(h//2,w//2,4)
        low16=np.fromfile(out/f'detail-low-{i}.rgba16f','<f2').reshape(shape).astype('f4')
        raw=np.fromfile(out/f'detail-raw-{i}.rgba16f','<f2').reshape(shape).astype('f4')
        assert np.isfinite(low16).all() and np.isfinite(raw).all()
        assert np.all(low16[:,:,3]==1) and np.all((low16[:,:,:3]>=0)&(low16[:,:,:3]<=1))
        low=low16[:,:,:3];cpu_low=a['low'];cpu_raw=infer(cpu_low,p)
        on_gpu_low=infer(low,p)
        ref,dist,gate=reconstruction(d,cpu_low,cpu_raw)
        observed,_,_=reconstruction(d,low,raw)
        old_reproduced,_,_=reconstruction(d,cpu_low,cpu_raw,False)
        assert np.max(np.abs(old_reproduced-old))<=2e-6,'hard reference mismatch'
        expected=codes(ref);stage=codes(observed)
        diagnostics={'low':error_stats(cpu_low,low),'infer_on_gpu_low':error_stats(on_gpu_low,raw),'infer_combined':error_stats(cpu_raw,raw),'hard_to_soft':error_stats(old,ref)}
        imgs={}
        for tag in ('baseline','detail'):
            off,on,repeat,denied=[np.fromfile(out/f'{tag}-{n}-{i}.rgba8','u1').reshape(-1,4) for n in ('off','on','repeat','denied')]
            np.testing.assert_array_equal(off,src);np.testing.assert_array_equal(denied,src)
            np.testing.assert_array_equal(on,repeat);np.testing.assert_array_equal(on[:,3],src[:,3])
            assert np.any(on[:,:3]!=src[:,:3]);imgs[tag]=on[:,:3].astype('f4')/255
            if tag=='detail':
                np.testing.assert_array_equal(np.fromfile(out/f'detail-stage-{i}.rgba8','u1').reshape(-1,4),on)
                diff=np.abs(on[:,:3].astype('i2')-expected.astype('i2'))
                err=int(diff.max())
                diagnostics['copyback_vs_cpu_codes']=error_stats(on[:,:3],expected)
                diagnostics['composition_using_gpu_stages_codes']=error_stats(on[:,:3],stage)
                diagnostics['over_one_code_near_old_cutoff']=int(np.count_nonzero((diff.max(1)>1)&(np.abs(dist-.0025)<=.0005)))
                diagnostics['over_one_code_pixels']=int(np.count_nonzero(diff.max(1)>1))
                flat=gate==0;np.testing.assert_array_equal(on[flat],src[flat])
        rows={n:P['regions'](d,x) for n,x in imgs.items()}
        overlay=None
        if 'ui' in d:
            u=d['ui'];overlay={n:float(np.mean(np.abs(x[u]-d['y'][u]))) for n,x in imgs.items()}
        b=rows['baseline'];v=rows['detail']
        # At least 5% relative improvement per fixture, no protected region regression.
        gate=(v['foreground']['model_mae']<=.95*b['foreground']['model_mae'] and all(v[k]['model_mae']<=min(b[k]['model_mae'],v[k]['identity_mae'])+.001 for k in ('background','skin_proxy','metal','stone','foliage','water_proxy') if k in v) and (overlay is None or overlay['detail']<=overlay['baseline']+.001))
        r['cases'][name]={'regions':rows,'overlay':overlay,'max_code_error':err,'parity_gate':err<=1,'stages':diagnostics,'quality_gate':bool(gate)}
        h,w=V['shape'](d)
        Image.fromarray(np.uint8(np.clip(np.concatenate([v.reshape(h,w,3) for v in [d['x'],imgs['baseline'],imgs['detail'],d['y']]],1),0,1)*255+.5)).save(out/(name+'.png'))
    r['quality_gate']=all(v['quality_gate'] for v in r['cases'].values())
    r['parity_gate']=all(v['parity_gate'] for v in r['cases'].values())
    r['candidate_gate']=r['quality_gate'] and r['parity_gate']
    (out/'report.json').write_text(json.dumps(r,indent=2,allow_nan=False))
    print('rgb_detail_actual_quality_json='+json.dumps(r,allow_nan=False))
    if not r['candidate_gate']:raise SystemExit('research candidate gate failed; inspect archived stage report')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('mode',choices=('prepare','verify'));a.add_argument('model',type=Path);a.add_argument('scenes',type=Path);a.add_argument('out',type=Path);v=a.parse_args()
    (prepare if v.mode=='prepare' else verify)(v.model,v.scenes,v.out)
