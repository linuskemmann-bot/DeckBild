"""Frozen selected model: test actual SPIR-V on rendered holdouts and
separately remove the privileged mask. No fitting or selection here."""
import argparse,hashlib,json,runpy,zipfile,subprocess
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
M=runpy.run_path(str(HERE.parent/'teacher/vnext-material-student.py'))
def unique(z,suffix):
    found=[n for n in z.namelist() if n==suffix or n.endswith('/'+suffix)]
    if len(found)!=1:raise ValueError((suffix,found))
    return z.read(found[0])
def rgba(x,alpha=1.):
    return np.concatenate([x,np.full((*x.shape[:2],1),alpha,'f4')],-1).astype('<f4')
def check(frozen,holdout,build,out):
    out.mkdir(parents=True,exist_ok=False)
    with zipfile.ZipFile(frozen) as z:
        training=json.loads(unique(z,'training-report.json'))
        assert training['selected_by_validation']=='half_detail'
        pkg=json.loads(unique(z,'half_detail.json'))
    assert pkg['sha256']==training['variants']['half_detail']['sha256']
    assert (pkg['factor'],pkg['local_width'],pkg['coarse_width'],pkg['outputs'],pkg['parameters'])==(2,12,0,4,388)
    p=M['unpack'](pkg);flat=np.asarray(pkg['weights'],dtype='<f4')
    report={'model_sha256':pkg['sha256'],'parameters':388,'nominal_mac_per_low_pixel':372,'source_storage':'fp16_representable','scenes':{},'runtime_approved':False}
    with zipfile.ZipFile(holdout) as z:
        held=json.loads(unique(z,'holdout-report.json'))
        assert held['gates']['half_detail'] is True
        for scene in sorted(held['scenes']):
            root=out/scene;root.mkdir()
            pair=root/'pair.npz';pair.write_bytes(unique(z,scene+'/pair.npz'))
            d=M['load'](pair,scene)
            # Input is representable in the destination FP16 texture. A bypass
            # must be bit-exact; avoid conflating imageStore rounding with edits.
            d={**d,'x':d['x'].astype('f2').astype('f4')}
            h,w=M['shape'](d);a=M['prepare'](d,2)
            assert d['meta']['source']['scene_sha256'] not in training['scene_sha256']
            rgba(d['x'].reshape(h,w,3),.75).tofile(root/'full.f32');rgba(a['low']).tofile(root/'low.f32')
            bad=a['low'].copy();bad[0,0,0]=np.nan;bad[-1,-1,1]=1.25;rgba(bad).tofile(root/'low-invalid.f32')
            for mask,name in [(d['mask'],'mask'),(np.ones(h*w,bool),'all-valid')]:
                np.repeat(mask.reshape(h,w,1),4,-1).astype('<f4').tofile(root/(name+'.f32'))
            flat.tofile(root/'weights-388.f32');flat[:-1].tofile(root/'weights-387.f32')
            rows={};imgs=[d['x']]
            for mode in (0,1,2,3,4):
                subprocess.run([str((build/'vnext-fixture').resolve()),str(build.resolve()),str(root.resolve()),str(mode),str(w),str(h),'local'],check=True)
                raw=np.fromfile(root/f'raw-{mode}.f16',dtype='<f2').astype('f4').reshape(h//2,w//2,4)
                result=np.fromfile(root/f'out-{mode}.f16',dtype='<f2').astype('f4').reshape(h*w,4)
                assert np.isfinite(raw).all() and np.isfinite(result).all() and (result[:,3]==.75).all()
                src=d['x'].astype('f2').astype('f4')
                if mode in (1,2):
                    assert (raw[...,3]==-2).all();np.testing.assert_array_equal(result[:,:3],src);continue
                if mode==3:
                    assert raw[0,0,3]==-2 and raw[-1,-1,3]==-2
                    np.testing.assert_array_equal(result[0,:3],src[0]);continue
                m='known_geometry_mask' if mode==0 else 'rgb_only_all_valid'
                data=d if mode==0 else {**d,'mask':np.ones_like(d['mask'])}
                expected=M['predict'](M['prepare'](data,2),p)
                e=float(np.max(np.abs(expected-result[:,:3])));assert e<=.001
                x,y=d['x'],d['y'];pred=result[:,:3];regions={name:d['mask']&(d['idx']==i) for i,name in enumerate(M['NAMES'],1)}
                regions.update(foreground=d['mask'],background=~d['mask'])
                rows[m]={'max_gpu_cpu_error':e,'regions':{}}
                for name,r in regions.items():
                    if r.any():
                        rows[m]['regions'][name]={'identity_mae':float(np.abs(x[r]-y[r]).mean()),'model_mae':float(np.abs(pred[r]-y[r]).mean()),'mean_change':float(np.abs(pred[r]-x[r]).mean())}
                imgs.append(pred)
            imgs.append(d['y']);Image.fromarray(np.uint8(np.clip(np.concatenate([v.reshape(h,w,3) for v in imgs],1),0,1)*255+.5)).save(out/(scene+'.png'))
            report['scenes'][scene]=rows
            # Keep rendered comparison and aggregate evidence only.
            import shutil
            shutil.rmtree(root)
    report['rgb_only_gate']=all(v['rgb_only_all_valid']['regions']['foreground']['model_mae']<v['rgb_only_all_valid']['regions']['foreground']['identity_mae'] and all(v['rgb_only_all_valid']['regions'][k]['model_mae']<=v['rgb_only_all_valid']['regions'][k]['identity_mae']+.001 for k in ('metal','floor','background') if k in v['rgb_only_all_valid']['regions']) for v in report['scenes'].values())
    report['limitations']='Lavapipe software Vulkan, no trusted game mask; RGB-only evaluation is on synthetic scenes, not a game/HUD or Steam Deck performance test.'
    (out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print('vnext_frozen_gpu_json='+json.dumps(report,allow_nan=False))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('frozen','holdout','build','out'):p.add_argument(n,type=Path)
    a=p.parse_args();check(a.frozen,a.holdout,a.build,a.out)
