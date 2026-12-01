"""Restore original verified Realism research inputs from persistent GitHub archive.
No extraction, DLL loading, or trust in arbitrary manifest paths. Strict source pin.
"""
import argparse,hashlib,os,pathlib,subprocess,tempfile,zipfile

REPO="linuskemmann-bot/DeckBild"
TAG="archive-realism-2026-12-01"
PINS={
    15509703937:("verified-proxy-candidate","f05c0e771b21569c16410d733088696a19c0b92dd0529a2b9fc271a9dc0ee90a"),
    15495050844:("sdr-candidate","af91755cfb786c70ba5a6e5d7df4c02eee434c292e13300c5c9cba4043905306"),
    15494866960:("sdr-scenes","0cb81c94479c5e71a239814783aded292a5465fa5f00bb05577d845c1e6a64c3"),
    15500130470:("hdr-candidate","40e34abd6ed9cd66ab24261a18d9031c54b8c20dc487a87a6483898fd2821bd3"),
    15501196551:("hdr-scrgb-quality","4a9dab33c4203c8f1165973c0080c3737ce615972ae1d4cced1534e8b96463f5"),
    15500661762:("hdr-pq-quality","4218f8a90bfbdab1253b17c46f7f6d4dd46830cbbcf4780115bf8ab7fa7bb7f7"),
}

def asset_name(id):
    name,_=PINS[id]
    return f"research-{name}-{id}.zip"

def verify(path,expected):
    h=hashlib.sha256()
    if not path.is_file() or path.is_symlink():raise ValueError("not a regular archive")
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    if h.hexdigest()!=expected:raise ValueError("pinned archive digest mismatch")
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:raise ValueError("invalid archive CRC")

def download(id,destination):
    _,expected=PINS[id]
    destination=pathlib.Path(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    if destination.exists() or destination.is_symlink():
        verify(destination,expected)
        return
    with tempfile.TemporaryDirectory(prefix=".restore-",dir=destination.parent) as tmp:
        name=asset_name(id)
        subprocess.run(["gh","release","download",TAG,"--repo",REPO,"--pattern",name,"--dir",tmp],check=True)
        candidate=pathlib.Path(tmp)/name
        verify(candidate,expected)
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(destination)
        os.replace(candidate,destination)
    print(f"restored_pinned_release_asset={id} sha256={expected}")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("id",type=int,choices=PINS)
    p.add_argument("destination",type=pathlib.Path)
    a=p.parse_args()
    download(a.id,a.destination)
