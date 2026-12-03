"""Exact release 0.3.78 -> CI-only checkpoint candidate. No game access."""
import sys,json,hashlib,zipfile
from pathlib import Path
from build_fixed_pair import pack,check,sha,manifest
base,out=map(Path,sys.argv[1:])
check(sha(base.read_bytes())=="7dca5801ea7a6b00ec0a286d362814b515223f0e38c4aaef80a0298f95ecbccc","base hash")
out.mkdir(parents=True,exist_ok=False)
root="DeckBild/"
with zipfile.ZipFile(base) as z:
    changes={root+"py_modules/measurement_bridge.py":Path(__file__).with_name("measurement_bridge_checkpoint.py").read_bytes(),
             root+"package.json":manifest(z.read(root+"package.json"),"0.3.78","0.3.79")}
pack(base,out/"DeckBild-0.3.79.zip","DeckBild",changes,{})
(out/"SHA256SUMS").write_text(sha((out/"DeckBild-0.3.79.zip").read_bytes())+"  DeckBild-0.3.79.zip\n")
