"""CI-only host direct-input transport on exact 0.3.83.
Does not contain the new observer binary; not a publishable package.
"""
import sys,zipfile
from pathlib import Path
from build_fixed_pair import pack,check,sha,manifest
base,out=map(Path,sys.argv[1:])
check(sha(base.read_bytes())=="88ec5490cbfae178968bf6af480616ad671a4088b5655412c9907107541aecb2","base hash")
out.mkdir(parents=True,exist_ok=False)
root="DeckBild/"
here=Path(__file__).resolve().parent
with zipfile.ZipFile(base) as z:
    changes={root+"py_modules/measurement_bridge.py":(here/"measurement_bridge_checkpoint.py").read_bytes()}
pack(base,out/"DeckBild-direct-input-transport-test.zip","DeckBild",changes,
     {root+"py_modules/"+n:(here/n).read_bytes() for n in ("direct_input_schema.py","direct_input_parser.py")})
(out/"SHA256SUMS").write_text(sha((out/"DeckBild-direct-input-transport-test.zip").read_bytes())+"  DeckBild-direct-input-transport-test.zip\n")
