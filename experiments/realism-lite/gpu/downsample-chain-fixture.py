"""Deterministic full-resolution-only input for the four-stage test."""
import sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1]);root.mkdir(parents=True,exist_ok=False)
h,w=20,28
y,x=np.indices((h,w),dtype=np.float32);u=x/(w-1);v=y/(h-1)
rgb=np.stack([.2+.45*u+.06*np.sin(7*v),.18+.5*v,.4+.12*np.cos(8*u+v)],axis=-1)
mask=((u-.5)**2+(v-.5)**2)<.18
for i in range(2):
    rgba=np.concatenate([np.clip(rgb+i*.006,0,1),(.4+.5*u)[...,None]],axis=-1)
    rgba.astype('<f4').tofile(root/f'full{i}.f32')
np.repeat(mask[...,None],4,axis=-1).astype('<f4').tofile(root/'mask.f32')
