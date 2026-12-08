"""Assemble a small additional DLL for the exact existing hardware test archive.
Review-only; no installation, distribution, or physical GPU approval.
"""
import hashlib,json,sys,zipfile
from pathlib import Path
BASE_SHA="a374776f5b432527f3d05b7c727decf5c7e099c370ea94da3a45eeb7edebc4e9"
BASE_SIZE=120352523
FUSED_REV="1ae00d8fd521d40f6bdb127eb2f70918fbfda997"
FUSED_ARTIFACT=16149503699
FUSED_RUN=48020179474
EVIDENCE_ARTIFACT=16150285700
CALLER_REV="45e74daae5b7a180d4e37f103e6a0e511e7b2c24"
def require(ok,why):
    if not ok:raise ValueError(why)
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def build(base,review,proof,out):
    require(base.stat().st_size==BASE_SIZE and digest(base)==BASE_SHA,"base archive")
    native=json.loads((review/"evidence.json").read_bytes())
    require(native["host_commit"]==FUSED_REV and native["runtime_approved"] is False and native["actual_game_route"] is False,"fused build identity")
    ev=json.loads(proof.read_bytes())
    require(ev["schema"]=="native-v11-fusion-review-v1" and ev["status"]=="passed" and ev["fixture_only"] is True and ev["runtime_approved"] is False and ev["physical_game_approved"] is False,"native comparison")
    pairs=ev["comparisons"]
    require(len(pairs)==9 and {(p["mode"],p["frame"]) for p in pairs}=={(m,i) for m in ("bypass","limit","probe") for i in range(3)} and all(p["bit_exact"] is True and p["baseline_sha256"]==p["fused_sha256"] for p in pairs),"native comparison exactness")
    with zipfile.ZipFile(base) as z:
        m=json.loads(z.read("package-manifest.json"))
        require(m["dll_revision"]=="85a1c4caccbbbcdba2f6d7ab346f24ffbdeaa743" and m["caller_revision"]==CALLER_REV and m["runtime_approved"] is False,"base manifest")
        orig=m["files"]["fixture/dxgi.dll"];caller=m["files"]["fixture/alpha-native-owner.exe"]
        for n in ("fixture/dxgi.dll","fixture/alpha-native-owner.exe"):
            require(hashlib.sha256(z.read(n)).hexdigest()==m["files"][n],"base file")
    dll=review/"OptiScaler.dll";sha=digest(dll)
    require(sha==(review/"OptiScaler.sha256").read_text(encoding="utf-8-sig").strip() and sha!=orig and 0<dll.stat().st_size<=32*1024*1024,"fused DLL")
    manifest=dict(schema="native-alpha-fused-overlay-v1",base_archive_sha256=BASE_SHA,base_dll_sha256=orig,caller_sha256=caller,
        caller_revision=CALLER_REV,fused_dll_revision=FUSED_REV,fused_dll_sha256=sha,fused_dll_size=dll.stat().st_size,
        qualified_software_run=FUSED_RUN,source_artifact=FUSED_ARTIFACT,comparison_artifact=EVIDENCE_ARTIFACT,
        runtime_approved=False,physical_game_approved=False)
    out.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(out,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for name,data in (("manifest.json",(json.dumps(manifest,sort_keys=True,separators=(",",":"))+"\n").encode()),("fused-dxgi.dll",dll.read_bytes())):
            i=zipfile.ZipInfo(name,(2024,1,1,0,0,0));i.external_attr=0o100644<<16;i.compress_type=zipfile.ZIP_DEFLATED;z.writestr(i,data)
    require(zipfile.ZipFile(out).testzip() is None,"overlay CRC")
    print("FUSED_HARDWARE_OVERLAY_READY",json.dumps(dict(manifest,overlay_sha256=digest(out),overlay_bytes=out.stat().st_size,physical_hardware_attested=False)))
if __name__=="__main__":build(*map(Path,sys.argv[1:]))
