"""Exact release 0.3.80 -> observer read-only locator candidate. No game access."""
import sys,json,hashlib,zipfile
from pathlib import Path
from build_fixed_pair import pack,check,sha,manifest
base,out=map(Path,sys.argv[1:])
check(sha(base.read_bytes())=="6ba26a74e602d53d8fa9891fea02cebb582020dd1126b7a5032f35c8a5729c8b","base hash")
out.mkdir(parents=True,exist_ok=False)
root="DeckBild/"
def replace(s,a,b):
    check(s.count(a)==1,"source anchor")
    return s.replace(a,b)
with zipfile.ZipFile(base) as z:
    source=z.read(root+"main.py").decode("utf-8")
    source=replace(source,'    def _game(self, appid, allow_native=False):\n',
'''    def _game(self, appid, allow_native=False):
        # All existing mutating callers retain the original idle gate.
        return self._locate_game(appid, allow_native, require_idle=True)

    def _observation_game(self, appid):
        # Fixed-session observer only: read-only path resolution. No public
        # RPC, profile operation, installer, reset, or mutation permission.
        if appid != "292030":
            raise ValueError("observer_profile_changed")
        return self._locate_game(appid, False, require_idle=False)

    def _locate_game(self, appid, allow_native=False, *, require_idle):
''')
    source=replace(source,'        if runtime.processes(appid) or patcher._running_executable(candidates):',
                   '        if require_idle and (runtime.processes(appid) or patcher._running_executable(candidates)):')
    changes={root+"main.py":source.encode("utf-8"),root+"py_modules/measurement_bridge.py":Path(__file__).with_name("measurement_bridge_checkpoint.py").read_bytes(),
             root+"package.json":manifest(z.read(root+"package.json"),"0.3.80","0.3.81")}
pack(base,out/"DeckBild-0.3.81.zip","DeckBild",changes,{})
(out/"SHA256SUMS").write_text(sha((out/"DeckBild-0.3.81.zip").read_bytes())+"  DeckBild-0.3.81.zip\n")
