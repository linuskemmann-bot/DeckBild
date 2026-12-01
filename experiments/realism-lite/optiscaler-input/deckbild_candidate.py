"""Read-only validation of a CI OptiScaler candidate.

A valid package is not device or installation approval. The caller must pin
the manifest digest independently; the manifest's self-reported hashes alone
are not a trust anchor. No files are extracted or installed here.
"""
import hashlib,json,os,re,stat,struct,zipfile
from pathlib import Path

UPSTREAM="90d9568d576d93ebb2d6c1c207596d21e9900651"
HEX=re.compile(r"[a-f0-9]{64}")

def digest(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        info=os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size>limit:raise ValueError("invalid file")
        h=hashlib.sha256();total=0
        while True:
            b=f.read(1024*1024)
            if not b:break
            total+=len(b)
            if total>limit:raise ValueError("file too large")
            h.update(b)
        return h.hexdigest()

def validate(folder,manifest_sha,commit):
    folder=Path(folder)
    if not isinstance(manifest_sha,str) or not HEX.fullmatch(manifest_sha):
        raise ValueError("unapproved manifest")
    manifest=folder/"candidate.json"
    if digest(manifest,16384)!=manifest_sha:raise ValueError("manifest hash mismatch")
    data=json.loads(manifest.read_text())
    if not isinstance(data,dict) or data.get("schema")!=1 or data.get("channel")!="realism-experimental-ci-only" or data.get("upstream_commit")!=UPSTREAM:
        raise ValueError("unexpected candidate")
    if data.get("device_tested") is not False or data.get("installation_approved") is not False:
        raise ValueError("unexpected approval metadata")
    if data.get("experiment_commit")!=commit or data.get("default_enabled") is not False or data.get("app_id")!="292030" or data.get("preview")!="sdr-rgba8-dx12-color-only" or data.get("requires_external_fg_off") is not True or data.get("hud_protection_verified") is not False:
        raise ValueError("unexpected Realism metadata")
    for key in ("dll_sha256","source_sha256"):
        if not isinstance(data.get(key),str) or not HEX.fullmatch(data[key]):raise ValueError("invalid digest")
    dll=folder/"OptiScaler.dll";source=folder/"OptiScaler-corresponding-source.zip"
    if digest(dll,128*1024*1024)!=data["dll_sha256"]:raise ValueError("DLL hash mismatch")
    if digest(source,1024*1024*1024)!=data["source_sha256"]:raise ValueError("source hash mismatch")
    with dll.open("rb") as f:
        head=f.read(64)
        if len(head)!=64 or head[:2]!=b"MZ":raise ValueError("invalid PE")
        offset=struct.unpack_from("<I",head,60)[0]
        if not 64<=offset<=1024*1024:raise ValueError("invalid PE offset")
        f.seek(offset);pe=f.read(26)
        if len(pe)!=26 or pe[:4]!=b"PE\0\0" or struct.unpack_from("<H",pe,4)[0]!=0x8664 or not struct.unpack_from("<H",pe,22)[0]&0x2000 or struct.unpack_from("<H",pe,24)[0]!=0x20b:
            raise ValueError("not a Windows x64 DLL")
    with zipfile.ZipFile(source) as z:
        names=z.namelist()
        if len(set(names))!=len(names) or not {"OptiScaler/LICENSE","OptiScaler/OptiScaler/inputs/FfxApi_Dx12.cpp","OptiScaler/OptiScaler/inputs/RealismHost.h","OptiScaler/OptiScaler/inputs/realism-kernel/embedded-kernel.h","DeckBild-experiment/teacher/student-v054.json","DeckBild-experiment/d3d12/presentation-preview.hlsl","DeckBild-experiment/UPSTREAM.txt"}.issubset(names):
            raise ValueError("incomplete corresponding source")
    if data.get("component_id")!="realism-0.9.5-"+data["dll_sha256"][:12]:raise ValueError("component identity mismatch")
    return {"state":"candidate_verified","id":"realism-0.9.5-"+data["dll_sha256"][:12],"dll_sha256":data["dll_sha256"],"installation_approved":False}
