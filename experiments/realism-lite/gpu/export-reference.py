"""Export v0.5.4 flat model and verify independent convolution/index conventions.
CPU reference only, does not execute Vulkan.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np

def load(path):
    model=json.loads(path.read_text())
    w=np.asarray(model['weights'],dtype='<f4')
    if model['parameters']!=375 or w.shape!=(375,) or not np.isfinite(w).all():
        raise ValueError('invalid model')
    return w

def scalar(patch,w):
    out=w[372:375].astype(np.float64).copy()
    for j in range(12):
        h=max(0.,float(w[324+j])+sum(float(patch[i])*float(w[j*27+i]) for i in range(27)))
        for c in range(3):out[c]+=h*float(w[336+c*12+j])
    return np.clip(out,-.15,.15)

def vector(patches,w):
    h=np.maximum(patches@w[:324].reshape(12,27).T+w[324:336],0)
    return np.clip(h@w[336:372].reshape(3,12).T+w[372:375],-.15,.15)

def self_test(w):
    rng=np.random.default_rng(2026)
    patches=rng.random((4096,27),dtype=np.float32)-.5
    ref=np.stack([scalar(p,w) for p in patches])
    actual=vector(patches,w)
    np.testing.assert_allclose(actual,ref,atol=2e-6,rtol=0)
    # Half-float residual storage: verify range and conversion tolerance.
    half=actual.astype(np.float16).astype(np.float32)
    assert np.abs(half-actual).max()<=0.000062
    print(json.dumps({'cpu_reference_patches':len(patches),'max_indexing_error':float(np.abs(actual-ref).max()),'max_half_storage_error':float(np.abs(half-actual).max())},indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('model',type=Path);p.add_argument('--output',type=Path);a=p.parse_args()
    w=load(a.model);self_test(w)
    if a.output:
        raw=w.tobytes()
        with a.output.open('xb') as f:f.write(raw)
        print(json.dumps({'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()},indent=2))
