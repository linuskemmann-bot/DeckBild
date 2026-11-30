"""Install the exact candidate as an additional local library entry.
Caller must run as Steam user under DeckBild's existing serialized operation lock.
No game writes, no external downloads, no automatic profile activation.
"""
import hashlib,json,os,re,shutil,stat,tempfile
from pathlib import Path
from deckyscaler.domain import library
from deckyscaler.infrastructure.library_store import LibraryStore

ID="telemetry-0.9.5-36df7e05aabd"
DLL_SHA="36df7e05aabd809335ed276b7bd68083a9144d1c25dddc5e68c300393cadcf2c"
STABLE_SHA="77e3ed76bed04e1fb32bacb5a72799ff172f3da22ed5231c0cf3e84fe6761662"
ORIGIN="https://github.com/linuskemmann-bot/DeckBild-Lab/actions/runs/46491614092"
MAX_TOTAL=1024*1024*1024
HEX=re.compile(r"[a-f0-9]{64}")

def file_sha(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        info=os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size>MAX_TOTAL:raise ValueError("invalid file")
        h=hashlib.sha256();n=0
        while True:
            b=f.read(1024*1024)
            if not b:break
            n+=len(b)
            if n>MAX_TOTAL:raise ValueError("file too large")
            h.update(b)
        return h.hexdigest(),n

def manifest(root):
    root=Path(root)
    if root.resolve(strict=True)!=root or not root.is_dir():raise ValueError("unsafe component directory")
    entries={};total=0
    for p in sorted(root.rglob("*")):
        if p.is_symlink() or p.resolve(strict=True)!=p:raise ValueError("component contains symlink")
        if p.is_dir():continue
        sha,size=file_sha(p)
        total+=size
        if total>MAX_TOTAL or len(entries)>=4096:raise ValueError("component size limit")
        entries[p.relative_to(root).as_posix()]=sha
    if library.missing_files(library.FAMILIES["0.9"],frozenset(entries)):raise ValueError("incomplete component")
    return entries

def installed_entry():
    return library.Installed(ID,"telemetry","0.9.5","20261116","0.9",ORIGIN,DLL_SHA,"experimental")

def install(store,payload,expected,confirmed=False):
    if confirmed is not True:raise ValueError("explicit opt-in required")
    if os.geteuid()==0:raise ValueError("Steam user required")
    if not isinstance(expected,dict) or not all(isinstance(k,str) and isinstance(v,str) and HEX.fullmatch(v) for k,v in expected.items()):
        raise ValueError("invalid pinned support manifest")
    payload=Path(payload)
    if file_sha(payload)[0]!=DLL_SHA:raise ValueError("unapproved candidate")
    stable=next((x for x in store.installed() if x.id=="stable-0.9.5" and x.channel=="stable" and x.family=="0.9" and x.sha256==STABLE_SHA),None)
    if stable is None:raise ValueError("Installiere zuerst den originalen OptiScaler 0.9.5 über Updates.")
    source=store.version_dir(stable.id)/library.FILES_DIRNAME
    if manifest(source)!=expected:raise ValueError("Originalbibliothek weicht vom geprüften Paket ab.")
    desired=dict(expected);desired["OptiScaler.dll"]=DLL_SHA
    dest=store.version_dir(ID)
    for folder in (store.root,store.versions_dir):
        if folder.is_symlink() or folder.resolve(strict=True)!=folder or folder.stat().st_uid!=os.geteuid():
            raise ValueError("unsafe library directory")
    if os.path.lexists(dest):
        if dest.is_symlink() or installed_entry() not in store.installed() or manifest(dest/library.FILES_DIRNAME)!=desired:
            raise ValueError("existing experimental component changed")
        return {"state":"already_installed","version":ID}
    # A unique directory on the same filesystem avoids replacing the original
    # or the stock installer's shared staging directory.
    stage=Path(tempfile.mkdtemp(prefix=".deckbild-telemetry-",dir=store.root))
    try:
        out=stage/library.FILES_DIRNAME
        shutil.copytree(source,out,symlinks=True)
        if manifest(out)!=expected:raise ValueError("support files changed during copy")
        target=out/"OptiScaler.dll"
        target.unlink()
        shutil.copyfile(payload,target)
        if manifest(out)!=desired:raise ValueError("experimental component failed verification")
        if os.path.lexists(dest):raise ValueError("destination appeared during setup")
        store.commit(stage,installed_entry())
        if manifest(dest/library.FILES_DIRNAME)!=desired:raise ValueError("committed component failed verification")
        return {"state":"installed","version":ID}
    finally:
        if stage.exists():shutil.rmtree(stage)
