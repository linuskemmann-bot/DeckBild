"""Pin original V11 weights and emit the exact raw FP32 ABI + C++ data."""
import hashlib,io,sys,json
from pathlib import Path
import numpy as np
EXPECTED_NPZ="7a85d6e10f7d209423493a2b4bd6cf7f44882e5cc6656c10023bf84a2e43c671"
EXPECTED_PACKED="28ca2be7a32c93504a2dc5fa7ca2e254e7465be1132138894a8e711acc78bb91"
ORDER=["stem.weight","stem.bias","body.0.depth.weight","body.0.depth.bias","body.0.mix.weight","body.0.mix.bias","body.1.depth.weight","body.1.depth.bias","body.1.mix.weight","body.1.mix.bias","out.weight","out.bias"]
SHAPES=[(16,11,1,1),(16,),(16,1,3,3),(16,),(16,16,1,1),(16,),(16,1,3,3),(16,),(16,16,1,1),(16,),(3,16,1,1),(3,)]
def sha(b):return hashlib.sha256(b).hexdigest()
raw=Path(sys.argv[1]).read_bytes()
if sha(raw)!=EXPECTED_NPZ:raise ValueError("NPZ digest")
with np.load(io.BytesIO(raw),allow_pickle=False) as a:
    if set(a.files)!=set(ORDER):raise ValueError("weights keys")
    for k,s in zip(ORDER,SHAPES):
        if a[k].shape!=s or a[k].dtype!=np.float32 or not np.isfinite(a[k]).all():raise ValueError(k)
    packed=b"".join(a[k].astype("<f4").tobytes() for k in ORDER)
if len(packed)!=4428 or sha(packed)!=EXPECTED_PACKED:raise ValueError("packed digest")
out=Path(sys.argv[2]);out.mkdir(exist_ok=True,parents=True)
(out/"weights.f32").write_bytes(packed)
# exact bytes; no float literal rounding or endian conversion.
(out/"provider-v11-weights.inc").write_text("alignas(4) static unsigned char dbWeights[]={\n"+",".join(str(x) for x in packed)+"\n};\nstatic_assert(sizeof(dbWeights)==4428);\n")
(out/"weights.json").write_text(json.dumps({"npz_sha256":sha(raw),"packed_sha256":sha(packed),"weights":1107,"bytes":4428},indent=2)+"\n")
print("V2_SOURCE_V11_WEIGHTS_PASS",sha(packed))
