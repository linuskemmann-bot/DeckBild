"""Independent NumPy reference of exact vNext candidate ABI and GPU safety."""
import argparse,runpy
from pathlib import Path
import numpy as np
M=runpy.run_path(str(Path(__file__).parent.parent/'teacher/vnext-material-student.py'))
W,H=64,48
def data(mask=True):
    y,x=np.indices((H,W),dtype='f4');u=x/(W-1);v=y/(H-1)
    color=np.stack([.3+.3*u+.07*np.sin(35*v),.2+.5*v+.035*np.sin(22*u),.4+.12*np.cos(23*u+v)],-1).astype('f2').astype('f4')
    valid=((u-.5)**2+(v-.5)**2<.2) if mask else np.ones((H,W),bool)
    return dict(x=color.reshape(-1,3),y=color.reshape(-1,3).copy(),mask=valid.ravel(),idx=np.ones(H*W,'i4'),meta={'source':{'height':H,'width':W}})
def weights():
    p=M['init']((2,12,8,True),3412);p[-2][:,3]=np.linspace(-.08,.12,20);p[-1][:]=[.02,-.015,.01,.10]
    return p
def rgba(x,alpha=1.):
    return np.concatenate([x,np.full((*x.shape[:2],1),alpha,'f4')],-1).astype('<f4')
def make(root):
    root.mkdir(exist_ok=True,parents=True);d=data();a=M['prepare'](d,2)
    rgba(d['x'].reshape(H,W,3),.75).tofile(root/'full.f32')
    rgba(a['low']).tofile(root/'low.f32')
    bad=a['low'].copy();bad[0,0,0]=np.nan;bad[-1,-1,1]=1.25
    rgba(bad).tofile(root/'low-invalid.f32')
    for mask,name in [(d['mask'],'mask'),(np.ones(H*W,bool),'all-valid')]:
        np.repeat(mask.reshape(H,W,1),4,-1).astype('<f4').tofile(root/(name+'.f32'))
    p=weights();flat=np.concatenate([v.ravel() for v in p]).astype('<f4');assert len(flat)==644
    flat.tofile(root/'weights-644.f32');flat[:-1].tofile(root/'weights-643.f32')
def verify(root):
    p=weights();d=data();src=rgba(d['x'].reshape(H,W,3),.75)
    for mode in range(5):
        raw=np.fromfile(root/f'raw-{mode}.f16',dtype='<f2').astype('f4').reshape(H//2,W//2,4)
        out=np.fromfile(root/f'out-{mode}.f16',dtype='<f2').astype('f4').reshape(H,W,4)
        assert np.isfinite(raw).all() and np.isfinite(out).all()
        np.testing.assert_array_equal(out[:,:,3],src[:,:,3])
        if mode in (1,2):
            assert (raw[...,3]==-2).all()
            np.testing.assert_array_equal(out,src.astype('f2').astype('f4'))
        elif mode==3:
            assert raw[0,0,3]==-2 and raw[-1,-1,3]==-2
            assert np.any(raw[...,3]>=-.25)
            np.testing.assert_array_equal(out[0,0],src[0,0].astype('f2').astype('f4'))
        else:
            d=data(mask=mode!=4);a=M['prepare'](d,2)
            v=M['M']['forward'](a,p)[0].reshape(H//2,W//2,4);lim=np.array([.1,.1,.1,.25])
            expected=np.clip(v,-lim,lim).astype('f2').astype('f4')
            e=M['predict'](a,p).reshape(H,W,3)
            assert np.max(np.abs(raw-expected))<=.00025
            assert np.max(np.abs(out[:,:,:3]-e))<=.001
            if mode==0:np.testing.assert_array_equal(out[:,:,:3][~d['mask'].reshape(H,W)],src[:,:,:3][~d['mask'].reshape(H,W)].astype('f2').astype('f4'))
            print('vnext_parity',mode,'raw_max',float(np.max(np.abs(raw-expected))),'output_max',float(np.max(np.abs(out[:,:,:3]-e))))
    print('vnext_gpu_contract_passed=5 context_features=8 model_weights=644 bounded_detail=1')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('make','verify'));p.add_argument('root',type=Path);a=p.parse_args()
    (make if a.mode=='make' else verify)(a.root)
