"""Deterministic mask fixtures and exact Vulkan output comparison.
No images from external models; odd 19x13 resolution tests partial workgroups.
"""
import argparse,runpy
from pathlib import Path
import numpy as np
F=runpy.run_path(str(Path(__file__).with_name('dispatch-fixture.py')))
W,H=F['W'],F['H']
def generate(root):
    root.mkdir(exist_ok=False)
    for name in ('original','all','checker','empty','border','nonfinite'):
        p=root/name;F['fixture'](p)
        mask=np.fromfile(p/'mask.f32',dtype='<f4').reshape(H,W,4)
        y,x=np.indices((H,W))
        if name=='all':mask[...,0]=1
        elif name=='checker':mask[...,0]=(x+y)%2
        elif name=='empty':mask[...,0]=0
        elif name=='border':mask[...,0]=((x==0)|(x==W-1)|(y==0)|(y==H-1))
        elif name=='nonfinite':
            mask[...,0]=1;mask[1,2,0]=np.nan;mask[8,10,0]=np.nan
        mask.tofile(p/'mask.f32')
def compare(a,b):
    count=0
    for p in sorted(a.iterdir()):
        for name in ['residual.f16',*(f'out{i}.f16' for i in range(5))]:
            x=(p/name).read_bytes();y=(b/p.name/name).read_bytes()
            if x!=y:raise ValueError(f'not bit-identical: {p.name}/{name}')
            count+=1
    print(f'tiled_composite_exact_buffers={count}')
    assert count==36
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['generate','compare']);p.add_argument('root',type=Path);p.add_argument('other',type=Path,nargs='?');a=p.parse_args()
    if a.mode=='generate':generate(a.root)
    else:compare(a.root,a.other)
