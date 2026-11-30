"""Create deterministic benchmark inputs, separate from tiny correctness fixture.
Usage: python benchmark-fixture.py directory W H LW LH
"""
import sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1]);w,h,lw,lh=map(int,sys.argv[2:])
if not (1<=lw<=w<=1920 and 1<=lh<=h<=1920):raise ValueError('invalid dimensions')
root.mkdir(exist_ok=False)
def color(w,h):
    y,x=np.mgrid[:h,:w];u=(x+.5)/w;v=(y+.5)/h
    return np.stack([.45+.22*np.sin(u*19+v*7),.4+.22*np.cos(v*15-u*6),.5+.2*np.sin(u*11-v*13),np.ones_like(u)],-1).astype('<f4')
full=color(w,h);low=color(lw,lh)
y,x=np.mgrid[:h,:w];mask=np.zeros_like(full);mask[...,0]=(((x+.5)/w-.5)**2+(((y+.5)/h-.5)*.8)**2<.15)
for name,a in [('full',full),('low',low),('mask',mask)]:a.tofile(root/(name+'.f32'))
