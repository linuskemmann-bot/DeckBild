"""Exact frozen RGB-only candidate on owned Vulkan images. No mask dependence.
Uses the previously frozen holdout, never re-fits or changes selection.
"""
import argparse,json,runpy,zipfile,os,subprocess
from pathlib import Path
import numpy as np
from PIL import Image
HERE=Path(__file__).parent
T=runpy.run_path(str(HERE.parent/'teacher/rgb-environment-student.py'))
V=T['V'];F=runpy.run_path(str(HERE/'vnext-frozen-check.py'))
def main(frozen,holdout,build,out):
    with zipfile.ZipFile(frozen) as z:
        training=json.loads(F['unique'](z,'training-report.json'));assert training['selected']=='rgb_texture_guard'
        pkg=json.loads(F['unique'](z,'rgb_texture_guard.json'))
    assert pkg['sha256']==training['models']['rgb_texture_guard']['sha256']
    assert pkg['rgb_only'] is True and pkg['texture_guard'] is True and pkg['parameters']==388
    p=V['unpack'](pkg);flat=np.asarray(pkg['weights'],'<f4')
    report={'sha256':pkg['sha256'],'runtime_approved':False,'scenes':{},'rgb_only':True}
    out.mkdir(parents=True,exist_ok=False)
    with zipfile.ZipFile(holdout) as z:
        held=json.loads(F['unique'](z,'holdout-report.json'));assert held['gates']['rgb_texture_guard']
        for name in sorted(held['scenes']):
            root=out/name;root.mkdir()
            pair=root/'pair.npz';pair.write_bytes(F['unique'](z,name+'/pair.npz'))
            d=V['load'](pair,name);d={**d,'x':d['x'].astype('f2').astype('f4')}
            h,w=V['shape'](d);a=T['prepare'](d,True)
            rgba=F['rgba'];rgba(d['x'].reshape(h,w,3),.75).tofile(root/'full.f32');rgba(a['low']).tofile(root/'low.f32')
            bad=a['low'].copy();bad[0,0,0]=np.nan;bad[-1,-1,1]=1.25;rgba(bad).tofile(root/'low-invalid.f32')
            for mask,n in [(d['mask'],'mask'),(np.ones(h*w,bool),'all-valid')]:
                np.repeat(mask.reshape(h,w,1),4,-1).astype('<f4').tofile(root/(n+'.f32'))
            flat.tofile(root/'weights-388.f32');flat[:-1].tofile(root/'weights-387.f32')
            env={**os.environ,'DECKBILD_RGB_TEXTURE_GUARD':'1'}
            for mode in (0,1,2,3,4):
                subprocess.run([str((build/'vnext-fixture').resolve()),str(build.resolve()),str(root.resolve()),str(mode),str(w),str(h),'local'],env=env,check=True)
            result=[np.fromfile(root/f'out-{i}.f16',dtype='<f2').astype('f4').reshape(h*w,4) for i in range(5)]
            assert all(np.isfinite(v).all() and (v[:,3]==.75).all() for v in result)
            # Changing the external mask cannot change a single output bit.
            np.testing.assert_array_equal(result[0],result[4])
            for i in (1,2):np.testing.assert_array_equal(result[i][:,:3],d['x'])
            np.testing.assert_array_equal(result[3][0,:3],d['x'][0])
            expected=T['predict'](a,p);pred=result[0][:,:3]
            error=float(np.max(np.abs(expected-pred)));assert error<=.001
            x,y=d['x'],d['y'];regions={n:d['mask']&(d['idx']==i) for i,n in enumerate(T['NAMES'],1)}
            regions.update(foreground=d['mask'],background=~d['mask'])
            metrics={n:{'identity':float(np.abs(x[r]-y[r]).mean()),'model':float(np.abs(pred[r]-y[r]).mean())} for n,r in regions.items() if r.any()}
            report['scenes'][name]={'gpu_cpu_max_error':error,'external_mask_bit_exact':True,'regions':metrics}
            Image.fromarray(np.uint8(np.clip(np.concatenate([v.reshape(h,w,3) for v in (x,pred,y)],1),0,1)*255+.5)).save(out/(name+'.png'))
            import shutil;shutil.rmtree(root)
    report['quality_gate']=all(v['regions']['foreground']['model']<v['regions']['foreground']['identity'] and all(v['regions'][k]['model']<=v['regions'][k]['identity']+.001 for k in ('metal','stone','foliage','water_proxy','background') if k in v['regions']) for v in report['scenes'].values())
    (out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print('rgb_texture_guard_gpu_json='+json.dumps(report,allow_nan=False))
    assert report['quality_gate']
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('frozen','holdout','build','out'):p.add_argument(n,type=Path)
    a=p.parse_args();main(a.frozen,a.holdout,a.build,a.out)
