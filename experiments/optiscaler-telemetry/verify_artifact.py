"""Verify the exact successful Lab artifact and stage only its four known files.
The archive digest and DLL digest are pinned from the successful Lab build.
No game files, component library, or Steam configuration are modified.
"""
import argparse, hashlib, json, shutil, tempfile, zipfile
from pathlib import Path
from deckbild_candidate import validate, digest

ARCHIVE_SHA="a448dc24b4ff688d733e422c16df0f460f718b48e77fa61c1c27f9def824a38a"
DLL_SHA="36df7e05aabd809335ed276b7bd68083a9144d1c25dddc5e68c300393cadcf2c"
SOURCE_SHA="82bd62977987605a49c8d17e0fff80487b08b4b218c3cd335ccf73217f2c02a5"
EXPERIMENT="0b05a6ffb57d6ef095197e2983e722e8670878a6"
LIMITS={"OptiScaler.dll":128*1024*1024,"OptiScaler-corresponding-source.zip":1024*1024*1024,
        "candidate.json":16384,"LICENSE":128*1024,"README.txt":16384}

def verify(archive,dest):
    archive=Path(archive);dest=Path(dest)
    if digest(archive,1024*1024*1024)!=ARCHIVE_SHA:raise ValueError("artifact hash mismatch")
    with zipfile.ZipFile(archive) as z:
        names=z.namelist()
        if len(set(names))!=len(names) or set(names)!=set(LIMITS):raise ValueError("unexpected artifact entries")
        dest.mkdir(parents=True,exist_ok=False)
        for name,limit in LIMITS.items():
            info=z.getinfo(name)
            if info.is_dir() or info.file_size>limit:raise ValueError("invalid entry")
            with z.open(info) as src,(dest/name).open("xb") as out:
                total=0
                while True:
                    data=src.read(1024*1024)
                    if not data:break
                    total+=len(data)
                    if total>limit:raise ValueError("entry exceeds limit")
                    out.write(data)
    manifest=dest/"candidate.json"
    data=json.loads(manifest.read_text())
    if data["dll_sha256"]!=DLL_SHA or data["source_sha256"]!=SOURCE_SHA or data["experiment_commit"]!=EXPERIMENT:
        raise ValueError("unexpected candidate provenance")
    result=validate(dest,digest(manifest,16384))
    print(json.dumps(result,sort_keys=True))
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("archive",type=Path)
    p.add_argument("destination",type=Path)
    a=p.parse_args();verify(a.archive,a.destination)
