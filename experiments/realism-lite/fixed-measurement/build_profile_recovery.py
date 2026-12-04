"""Recovery-only host update, identical GPU DLL and all other package contents."""
import sys,zipfile
from pathlib import Path
from build_fixed_pair import pack,check,sha,manifest
base,out=map(Path,sys.argv[1:])
check(sha(base.read_bytes())=="07c4ffdc7c0b3c72a74e9d3b9874c60bb6bd8e23d19715f677591ccee805e62b","base")
out.mkdir(parents=True,exist_ok=False)
root="DeckBild/";here=Path(__file__).resolve().parent
with zipfile.ZipFile(base) as old:
    changes={root+"py_modules/measurement_bridge.py":(here/"measurement_bridge_checkpoint.py").read_bytes()}
    for n in ("package.json","plugin.json"):
        changes[root+n]=manifest(old.read(root+n),"0.3.85","0.3.86")
dest=out/"DeckBild-0.3.86.zip"
pack(base,dest,"DeckBild",changes,{})
with zipfile.ZipFile(dest) as z:
    check(sha(z.read(root+"realism/OptiScaler.dll"))=="5ce90e5a1451e65eb3cbb165cf921d90e0e03b6a560255b3819303c2fc20a372","unchanged GPU DLL")
(out/"SHA256SUMS").write_text(sha(dest.read_bytes())+"  "+dest.name+"\n")
