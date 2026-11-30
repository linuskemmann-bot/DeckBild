"""Deterministic full-resolution-only input for the four-stage test."""
import sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1]);root.mkdir(parents=True,exist_ok=False)
h,w=19,27
y,x=np.indices((h,w),dtype=np.float32);u=x/(w-1);v=y/(h-1)
rgb=np.stack([.2+.45*u+.06*np.sin(7*v),.18+.5*v,.4+.12*np.cos(8*u+v)],axis=-1)
mask=((u-.5)**2+(v-.5)**2)<.18
for i in range(2):
    rgba=np.concatenate([np.clip(rgb+i*.006,0,1),(.4+.5*u)[...,None]],axis=-1)
    rgba.astype('<f4').tofile(root/f'full{i}.f32')
np.repeat(mask[...,None],4,axis=-1).astype('<f4').tofile(root/'mask.f32')

# Frame 0 is a plane at depth 2. Frame 1 introduces nearer/farther
# disocclusion and a moving object; a mixed block must reject history.
geo0=np.zeros((h,w,4),dtype='<f4');geo0[...,:2]=2
geo1=geo0.copy();geo1[...,2]=1.0
geo1[:,13:,:2]=5;geo1[:,13:,2]=-1.0
geo0.tofile(root/'geo0.f32');geo1.tofile(root/'geo1.f32')
