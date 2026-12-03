"""Exact release 0.3.79 -> CI-only checkpoint candidate. No game access."""
import sys,json,hashlib,zipfile
from pathlib import Path
from build_fixed_pair import pack,check,sha,manifest
base,out=map(Path,sys.argv[1:])
check(sha(base.read_bytes())=="b82b72727140b4bcf13b7a5d52291a42e2993e6708575f7ebdfab4b8a2735f95","base hash")
out.mkdir(parents=True,exist_ok=False)
root="DeckBild/"
with zipfile.ZipFile(base) as z:
    changes={root+"py_modules/measurement_bridge.py":Path(__file__).with_name("measurement_bridge_checkpoint.py").read_bytes(),
             root+"package.json":manifest(z.read(root+"package.json"),"0.3.79","0.3.80")}
pack(base,out/"DeckBild-0.3.80.zip","DeckBild",changes,{})
(out/"SHA256SUMS").write_text(sha((out/"DeckBild-0.3.80.zip").read_bytes())+"  DeckBild-0.3.80.zip\n")
