"""Exact release 0.3.80 -> CI-only checkpoint candidate. No game access."""
import sys,json,hashlib,zipfile
from pathlib import Path
from build_fixed_pair import pack,check,sha,manifest
base,out=map(Path,sys.argv[1:])
check(sha(base.read_bytes())=="6ba26a74e602d53d8fa9891fea02cebb582020dd1126b7a5032f35c8a5729c8b","base hash")
out.mkdir(parents=True,exist_ok=False)
root="DeckBild/"
with zipfile.ZipFile(base) as z:
    changes={root+"py_modules/measurement_bridge.py":Path(__file__).with_name("measurement_bridge_checkpoint.py").read_bytes(),
             root+"package.json":manifest(z.read(root+"package.json"),"0.3.80","0.3.81")}
pack(base,out/"DeckBild-0.3.81.zip","DeckBild",changes,{})
(out/"SHA256SUMS").write_text(sha((out/"DeckBild-0.3.81.zip").read_bytes())+"  DeckBild-0.3.81.zip\n")
