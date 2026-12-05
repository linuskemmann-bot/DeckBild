"""Final release preflight. Actual packaged component installer, pinned original
OptiScaler archive, disposable Linux library. No real Steam/game changes."""
import hashlib,json,os,sys,tempfile
from pathlib import Path
assert os.geteuid()!=0,"must run as unprivileged user"
package=Path(sys.argv[1]).resolve();original=Path(sys.argv[2]).resolve()
sys.path.insert(0,str(package/"py_modules"))
from realism_pin import ID,DLL_SHA,SUPPORT_SHA
from realism_install_component import STABLE_SHA,install,manifest
from deckyscaler.infrastructure.library_store import LibraryStore
from deckyscaler.domain import library
raw=(package/"realism/support-manifest.json").read_bytes()
assert hashlib.sha256(raw).hexdigest()==SUPPORT_SHA
expected=json.loads(raw)
# Support archive has already been checked against the exact upstream archive SHA.
assert manifest(original)==expected,"original support tree differs from pinned manifest"
with tempfile.TemporaryDirectory(prefix="deckbild-final-install-") as tmp:
    store=LibraryStore(Path(tmp)/"library")
    stage=store.staging("stable-0.9.5")
    import shutil
    shutil.copytree(original,stage/library.FILES_DIRNAME,dirs_exist_ok=True)
    entry=library.Installed("stable-0.9.5","stable","0.9.5","20261116","0.9","https://github.com/optiscaler/OptiScaler/releases",STABLE_SHA,"stable")
    store.commit(stage,entry)
    source=store.version_dir(entry.id)/library.FILES_DIRNAME
    assert manifest(source)==expected
    payload=package/"realism/OptiScaler.dll"
    result=install(store,payload,expected,confirmed=True)
    assert result=={"state":"installed","version":ID},result
    installed=store.version_dir(ID)/library.FILES_DIRNAME
    desired=dict(expected);desired["OptiScaler.dll"]=DLL_SHA
    assert manifest(installed)==desired
    assert manifest(source)==expected
    assert install(store,payload,expected,confirmed=True)=={"state":"already_installed","version":ID}
    print("FINAL_INSTALL_PASS",json.dumps({"component":ID,"support_files":len(expected),"original_preserved":True,"repeat_install":True,"dll_sha256":DLL_SHA,"provider_sha256":expected["amd_fidelityfx_upscaler_dx12.dll"]}),flush=True)
