"""Verify independent one-pass shader using generated fixtures and all widths.
The actual model holdout gate is separate; synthetic shader parity is not quality.
"""
import argparse,runpy,subprocess
from pathlib import Path
import numpy as np
HERE=Path(__file__).parent
T=runpy.run_path(str(HERE.parent/'teacher/nr-axial-student.py'))
W,H=64,48
def data():
    yy,xx=np.indices((H,W),dtype='f4');u=xx/(W-1);v=yy/(H-1)
    x=np.stack([.3+.3*u+.07*np.sin(35*v),.2+.5*v+.035*np.sin(22*u),.4+.12*np.cos(23*u+v)],-1)
    x[:16,:16]=.5;x=x.astype('f2').astype('f4')
    return dict(x=x.reshape(-1,3),y=x.reshape(-1,3).copy(),mask=np.ones(W*H,bool),idx=np.ones(W*H,'i4'),meta={'source':{'height':H,'width':W}})
def main(build,root):
    root.mkdir(exist_ok=True,parents=True);d=data()
    src=np.concatenate([d['x'],np.full((H*W,1),.75,'f4')],1).astype('<f4')
    src.tofile(root/'full.f32');invalid=src.copy();invalid[10*W+10,0]=1.25;invalid.tofile(root/'invalid.f32')
    a=T['prepare'](d)
    for n in (6,8,12):
        p=T['init'](n,2231);p[-1][:]=[.03,-.02,.04,.12]
        flat=np.concatenate([v.ravel() for v in p]).astype('<f4');flat.tofile(root/'weights.f32');flat[:-1].tofile(root/'weights-short.f32')
        for mode in range(8):
            subprocess.run([str((build/'nr-axial-fixture').resolve()),str(build.resolve()),str(root.resolve()),str(W),str(H),str(n),str(mode)],check=True)
            out=np.fromfile(root/f'out-{mode}.f16',dtype='<f2').astype('f4').reshape(H*W,4)
            assert np.isfinite(out).all() and (out[:,3]==.75).all()
            if mode in (1,2,6,7):np.testing.assert_array_equal(out,src);continue
            if mode==3:
                # The finite source neighbor must be preserved if one tap is invalid.
                np.testing.assert_array_equal(out[10*W+11],src[10*W+11]);continue
            e=T['predict'](a,p,0. if mode==5 else 1.,0. if mode==4 else 1.)
            err=float(np.max(np.abs(out[:,:3]-e)));assert err<=.001
            flatmask=(a['tone']==0)&(a['structure']==0)
            np.testing.assert_array_equal(out[flatmask],src[flatmask])
            print('nr_axial_parity',n,mode,err)
    print('nr_axial_gpu_cases=24 all_off_exact=1 flat_exact=1 independent_tone_structure=1')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('fixtures',type=Path);a=p.parse_args();main(a.build,a.fixtures)
