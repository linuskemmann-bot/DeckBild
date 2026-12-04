"""Exact release 0.3.81 -> CI-only checkpoint candidate. No game access."""
import sys,json,hashlib,zipfile
from pathlib import Path
from build_fixed_pair import pack,check,sha,manifest
base,out=map(Path,sys.argv[1:])
check(sha(base.read_bytes())=="740c003ce005fd0c1429a12e2eba36a5878f75a33a6ec4e83b570713f89a0910","base hash")
out.mkdir(parents=True,exist_ok=False)
root="DeckBild/"
def replace_once(s,a,b):
    check(s.count(a)==1,"source anchor")
    return s.replace(a,b)
def backend(s):
    # All mutation callers retain the original private method and guard.
    # The observer gets only a separately scoped read-only locator.
    s=replace_once(s,'    def _game(self, appid, allow_native=False):', '''    def _game(self, appid, allow_native=False):
        return self._locate_game(appid, allow_native, require_stopped=True)

    def _observer_game(self, appid):
        """Read-only path discovery for the qualified Witcher observer."""
        if appid != "292030":
            raise ValueError("observer game unsupported")
        return self._locate_game(appid, False, require_stopped=False)

    def _locate_game(self, appid, allow_native, *, require_stopped):''')
    return replace_once(s,'        if runtime.processes(appid) or patcher._running_executable(candidates):',
                          '        if require_stopped and (runtime.processes(appid) or patcher._running_executable(candidates)):')
with zipfile.ZipFile(base) as z:
    changes={root+"main.py":backend(z.read(root+"main.py").decode("utf-8-sig")).encode(),
             root+"py_modules/measurement_bridge.py":Path(__file__).with_name("measurement_bridge_checkpoint.py").read_bytes(),
             root+"package.json":manifest(z.read(root+"package.json"),"0.3.81","0.3.82")}
pack(base,out/"DeckBild-0.3.82.zip","DeckBild",changes,{})
(out/"SHA256SUMS").write_text(sha((out/"DeckBild-0.3.82.zip").read_bytes())+"  DeckBild-0.3.82.zip\n")
