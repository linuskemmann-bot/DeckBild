"""Pin the trained V11 candidate; never promote on training success alone."""
import hashlib,io,json,sys,zipfile
from pathlib import Path
import numpy as np
ZIP_SHA="29fe78a709c20e68ca16eb7ab0ecabb1801062a903f90c9056743e1fe3050309"
MODEL_SHA="7a85d6e10f7d209423493a2b4bd6cf7f44882e5cc6656c10023bf84a2e43c671"
def sha(b):return hashlib.sha256(b).hexdigest()
archive,header,receipt=map(Path,sys.argv[1:])
assert sha(archive.read_bytes())==ZIP_SHA
with zipfile.ZipFile(archive) as z:
    assert set(z.namelist())=={"balanced.npz","blind.json","frozen.json","detail.npz","temporal.npz"}
    raw=z.read("balanced.npz")
    assert sha(raw)==MODEL_SHA
    blind=json.loads(z.read("blind.json"))
    frozen=json.loads(z.read("frozen.json"))
assert blind["selected"]==frozen["selected"]=="balanced"
assert blind["candidate_quality_pass"] is True and blind["runtime_approved"] is False
assert frozen["parameters"]==1107 and frozen["dilation"]==[1,4] and frozen["runtime_approved"] is False
shape={"stem.weight":(16,11,1,1),"stem.bias":(16,)}
for i in range(2):
    shape.update({f"body.{i}.depth.weight":(16,1,3,3),f"body.{i}.depth.bias":(16,),
                  f"body.{i}.mix.weight":(16,16,1,1),f"body.{i}.mix.bias":(16,)})
shape.update({"out.weight":(3,16,1,1),"out.bias":(3,)})
with np.load(io.BytesIO(raw),allow_pickle=False) as data:
    assert set(data.files)==set(shape)
    assert all(data[k].shape==v and data[k].dtype==np.float32 and np.isfinite(data[k]).all() for k,v in shape.items())
    weights=np.concatenate([data[k].ravel() for k in shape]).astype("<f4").tobytes()
assert len(weights)==4428
header.write_text("#pragma once\nstatic const unsigned char deckbild_qualified_weights[]={"+",".join(map(str,weights))+"};\n",encoding="ascii")
receipt.write_text(json.dumps({"schema":"runway-alpha-model-v1","artifact_sha256":ZIP_SHA,"model_sha256":MODEL_SHA,"weights_sha256":sha(weights),"parameters":1107,"dilation":[1,4],"source":"V11 balanced","synthetic_quality_pass":True,"runtime_approved":False,"physical_game_approved":False},indent=2)+"\n")
print("V11_MODEL_PIN",receipt.read_text(),flush=True)
