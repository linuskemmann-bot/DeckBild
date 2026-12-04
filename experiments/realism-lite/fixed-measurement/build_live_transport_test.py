"""CI-only host live readback receipt transport on exact 0.3.84.
Old DLL remains untouched: no live activation or publishable package.
"""
import sys,zipfile
from pathlib import Path
from build_fixed_pair import pack,check,sha
base,out=map(Path,sys.argv[1:])
check(sha(base.read_bytes())=="c84f9273e25ede602a184fbb74814f586cbb92e98f7fd601e2427702f0e01a08","base hash")
out.mkdir(parents=True,exist_ok=False)
root="DeckBild/"
here=Path(__file__).resolve().parent
changes={root+"py_modules/measurement_bridge.py":(here/"measurement_bridge_checkpoint.py").read_bytes()}
pack(base,out/"DeckBild-live-readback-transport-test.zip","DeckBild",changes,
     {root+"py_modules/"+n:(here/n).read_bytes() for n in ("live_readback_schema.py","live_readback_parser.py","live_measurement_lease.py")})
(out/"SHA256SUMS").write_text(sha((out/"DeckBild-live-readback-transport-test.zip").read_bytes())+"  DeckBild-live-readback-transport-test.zip\n")
