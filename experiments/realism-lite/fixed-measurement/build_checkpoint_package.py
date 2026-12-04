"""Exact release 0.3.82 -> CI-only checkpoint candidate. No game access."""
import sys,json,hashlib,zipfile
from pathlib import Path
from build_fixed_pair import pack,check,sha,manifest
base,out=map(Path,sys.argv[1:])
check(sha(base.read_bytes())=="df169048c12e3b30bea7ad82bf32be65eb3886e7dcba65023d40c7511dc57517","base hash")
out.mkdir(parents=True,exist_ok=False)
root="DeckBild/"
with zipfile.ZipFile(base) as z:
    changes={root+"py_modules/measurement_bridge.py":Path(__file__).with_name("measurement_bridge_checkpoint.py").read_bytes(),
             root+"package.json":manifest(z.read(root+"package.json"),"0.3.82","0.3.83")}
pack(base,out/"DeckBild-0.3.83.zip","DeckBild",changes,{root+"py_modules/"+n:Path(__file__).with_name(n).read_bytes() for n in ("observer_route_schema.py","observer_route_capture.py")})
(out/"SHA256SUMS").write_text(sha((out/"DeckBild-0.3.83.zip").read_bytes())+"  DeckBild-0.3.83.zip\n")
