"""Pack the independently trained DeckBild v054 model for mixed INT8/FP32.
No NVIDIA model data. 147 little-endian uint32 words, row padding explicit.
"""
import argparse, hashlib, json
from pathlib import Path
import numpy as np

def pack(w):
    if w.shape!=(375,) or not np.isfinite(w).all():raise ValueError("invalid v054 weights")
    rows=w[:324].reshape(12,27)
    scales=np.maximum(np.max(np.abs(rows),axis=1),1e-12)/127
    q=np.clip(np.rint(rows/scales[:,None]),-127,127).astype(np.int8)
    padded=np.zeros((12,28),dtype=np.int8);padded[:,:27]=q
    # 84 uint words, 12 fused input/weight scales, 12 biases, 36 head weights, 3 head biases.
    result=padded.tobytes()+np.asarray(scales*np.float32(.5/127),dtype="<f4").tobytes()+w[324:].astype("<f4").tobytes()
    assert len(result)==588
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("model",type=Path);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    w=np.asarray(json.loads(a.model.read_text())["weights"],dtype=np.float32)
    result=pack(w)
    with a.output.open("xb") as f:f.write(result)
    print("mixed_package_bytes="+str(len(result))+" sha256="+hashlib.sha256(result).hexdigest())
