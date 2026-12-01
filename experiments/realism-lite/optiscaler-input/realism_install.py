"""Fixed-path install launcher for the experimental DeckBild build.

Only the Steam user's own library can be modified. This is called by the
existing DeckBild serialized apply operation, before any game patch changes.
"""
import json,os,pwd,subprocess,sys
from pathlib import Path
from realism_install_component import ID,install
from realism_pin import SUPPORT_SHA
import hashlib
from deckyscaler.infrastructure.library_store import LibraryStore

def ensure(home,user):
    if not isinstance(user,str) or not user or user=="root":
        raise ValueError("Steam-Benutzer nicht eindeutig.")
    try:
        account=pwd.getpwnam(user)
    except KeyError as exc:
        raise ValueError("Steam-Benutzer nicht gefunden.") from exc
    if account.pw_uid==0 or os.geteuid() not in (0,account.pw_uid) or Path(account.pw_dir).resolve()!=Path(home).resolve():
        raise ValueError("Steam-Bibliothek nicht eindeutig.")
    # Decky ships as a PyInstaller binary. sys.executable may be PluginLoader,
    # not a Python interpreter; never invoke it as a child.
    python=Path("/usr/bin/python3")
    if not python.is_file() or not os.access(python,os.X_OK):
        raise ValueError("System-Python ist nicht verfügbar.")
    args=[str(python),"-E","-s",str(Path(__file__).resolve()),"install"]
    kwargs=dict(user=account.pw_uid,group=account.pw_gid,extra_groups=[]) if os.geteuid()==0 else {}
    try:
        result=subprocess.run(args,env={"HOME":account.pw_dir,"PATH":"/usr/bin:/bin","LANG":"C.UTF-8"},
            capture_output=True,text=True,timeout=180,check=False,**kwargs)
        data=json.loads(result.stdout)
        if result.returncode or data.get("state") not in ("installed","already_installed") or data.get("version")!=ID:
            raise ValueError(str(data.get("error","Realism-Installation fehlgeschlagen."))[:300])
    except (OSError,subprocess.TimeoutExpired,TypeError,json.JSONDecodeError) as exc:
        raise ValueError("Realism-Komponente konnte nicht sicher eingerichtet werden.") from exc
    return ID

def run_local():
    if len(sys.argv)!=2 or sys.argv[1]!="install" or os.geteuid()==0:
        raise ValueError("Steam-Benutzer und ausdrücklicher Installationsaufruf erforderlich.")
    account=pwd.getpwuid(os.geteuid())
    if Path.home().resolve()!=Path(account.pw_dir).resolve():raise ValueError("Unbekanntes Benutzerverzeichnis.")
    root=Path(__file__).resolve().parent.parent/"realism"
    manifest=root/"support-manifest.json"
    if manifest.is_symlink() or not manifest.is_file() or manifest.stat().st_size>1024*1024:raise ValueError("Prüfmanifest fehlt.")
    raw=manifest.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SUPPORT_SHA:raise ValueError("Realism-Prüfmanifest verändert.")
    expected=json.loads(raw)
    return install(LibraryStore(Path(account.pw_dir)/"deckbild"/"library"),root/"OptiScaler.dll",expected,confirmed=True)

if __name__=="__main__":
    try:print(json.dumps(run_local()))
    except (ValueError,OSError,KeyError,TypeError) as e:
        print(json.dumps({"state":"error","error":str(e)[:300]}))
        raise SystemExit(1)
