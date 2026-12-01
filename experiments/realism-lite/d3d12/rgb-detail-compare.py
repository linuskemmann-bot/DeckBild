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
def verify(base,scenes,out):
    p,_=load_model(base);r={'cases':{},'runtime_approved':False,'target':'Blender synthetic appearance, not DLSS reference'}
    for i,(name,d) in enumerate(cases(scenes)):
        src=np.fromfile(out/f'source-{i}.rgba8','u1').reshape(-1,4)
        d={**d,'x':src[:,:3].astype('f4')/255}
        a=R['prepare'](d,True);ref=R['predict'](a,p);expected=np.uint8(np.clip(ref,0,1)*255+.5)
        imgs={}
        for tag in ('baseline','detail'):
            off,on,repeat,denied=[np.fromfile(out/f'{tag}-{n}-{i}.rgba8','u1').reshape(-1,4) for n in ('off','on','repeat','denied')]
            np.testing.assert_array_equal(off,src);np.testing.assert_array_equal(denied,src)
            np.testing.assert_array_equal(on,repeat);np.testing.assert_array_equal(on[:,3],src[:,3])
            assert np.any(on[:,:3]!=src[:,:3]);imgs[tag]=on[:,:3].astype('f4')/255
            if tag=='detail':
                err=int(np.max(np.abs(on[:,:3].astype('i2')-expected.astype('i2'))));assert err<=1,err
                flat=np.all(a['coef']==0,axis=1);np.testing.assert_array_equal(on[flat],src[flat])
        rows={n:P['regions'](d,x) for n,x in imgs.items()}
        overlay=None
        if 'ui' in d:
            u=d['ui'];overlay={n:float(np.mean(np.abs(x[u]-d['y'][u]))) for n,x in imgs.items()}
        b=rows['baseline'];v=rows['detail']
        # At least 5% relative improvement per fixture, no protected region regression.
        gate=(v['foreground']['model_mae']<=.95*b['foreground']['model_mae'] and all(v[k]['model_mae']<=min(b[k]['model_mae'],v[k]['identity_mae'])+.001 for k in ('background','skin_proxy','metal','stone','foliage','water_proxy') if k in v) and (overlay is None or overlay['detail']<=overlay['baseline']+.001))
        r['cases'][name]={'regions':rows,'overlay':overlay,'max_code_error':err,'quality_gate':bool(gate)}
        h,w=V['shape'](d)
        Image.fromarray(np.uint8(np.clip(np.concatenate([v.reshape(h,w,3) for v in [d['x'],imgs['baseline'],imgs['detail'],d['y']]],1),0,1)*255+.5)).save(out/(name+'.png'))
    r['quality_gate']=all(v['quality_gate'] for v in r['cases'].values())
    (out/'report.json').write_text(json.dumps(r,indent=2,allow_nan=False))
    print('rgb_detail_actual_quality_json='+json.dumps(r,allow_nan=False))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('mode',choices=('prepare','verify'));a.add_argument('model',type=Path);a.add_argument('scenes',type=Path);a.add_argument('out',type=Path);v=a.parse_args()
    (prepare if v.mode=='prepare' else verify)(v.model,v.scenes,v.out)
