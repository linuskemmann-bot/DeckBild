"""Package an experimental build and its exact patched source for CI review.
Never installs anything; no Steam files, credentials, or build caches included.
"""
import argparse, hashlib, json, pathlib, shutil, subprocess, zipfile

PIN="90d9568d576d93ebb2d6c1c207596d21e9900651"
HERE=pathlib.Path(__file__).resolve().parent

def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()

def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args])

def package(root,dll,dest):
    root=root.resolve();dll=dll.resolve();dest=dest.resolve()
    if git(root,"rev-parse","HEAD").decode().strip()!=PIN:
        raise ValueError("unexpected upstream")
    expected=(root/"x64"/"Release").resolve()
    if dll.name.casefold()!="optiscaler.dll":raise ValueError(f"unexpected binary name: {dll.name}")
    if not dll.is_file():raise ValueError(f"binary missing: {dll}")
    if not dll.is_relative_to(expected):raise ValueError(f"binary outside build directory: {dll}; expected {expected}")
    paths=set(git(root,"ls-files","--recurse-submodules","-z").decode("utf-8").split("\0"))
    paths.discard("")
    paths.update(("OptiScaler/inputs/RealismInput.h","OptiScaler/inputs/RealismHost.h","OptiScaler/inputs/RealismNative.h","OptiScaler/inputs/RealismFGObserve.h"))
    paths.update(p.relative_to(root).as_posix() for p in (root/"OptiScaler/inputs/realism-kernel").glob("*.h"))
    if "OptiScaler/inputs/realism-kernel/embedded-kernel.h" not in paths:raise ValueError("missing embedded kernel")
    if "LICENSE" not in paths or "OptiScaler/inputs/FfxApi_Dx12.cpp" not in paths:
        raise ValueError("missing corresponding source")
    dest.mkdir(parents=True,exist_ok=False)
    source=dest/"OptiScaler-corresponding-source.zip"
    with zipfile.ZipFile(source,"w",zipfile.ZIP_DEFLATED,compresslevel=5,allowZip64=True) as z:
        for rel in sorted(paths):
            p=root/rel
            if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root):
                raise ValueError("unexpected source entry: "+rel)
            z.write(p,"OptiScaler/"+rel)
        project=HERE.parent
        for folder in (HERE,project/"d3d12"):
            for p in sorted(folder.iterdir()):
                if p.is_file() and p.suffix in (".h",".hlsl",".hlsli",".cpp",".py",".md"):
                    z.write(p,"DeckBild-experiment/"+p.relative_to(project).as_posix())
        for rel in ("teacher/student-v054.json","gpu/export-reference.py","ALPHA-COMPATIBILITY.md"):
            z.write(project/rel,"DeckBild-experiment/"+rel)
        z.write(project.parent.parent/".github/workflows/realism-optiscaler-input.yml",
                "DeckBild-experiment/realism-optiscaler-input.yml")
        dual=project.parent.parent/".github/workflows/realism-dual-host.yml"
        if dual.is_file() and (root/"OptiScaler/inputs/realism-kernel/embedded-hdr-direct.h").is_file():
            z.write(dual,"DeckBild-experiment/realism-dual-host.yml")
        z.writestr("DeckBild-experiment/UPSTREAM.txt",
                   PIN+"\n"+git(root,"submodule","status","--recursive").decode())
    with zipfile.ZipFile(source) as z:
        if z.testzip() is not None:raise ValueError("damaged source archive")
    target=dest/"OptiScaler.dll"
    shutil.copyfile(dll,target)
    shutil.copyfile(root/"LICENSE",dest/"LICENSE")
    manifest={"schema":1,"channel":"realism-experimental-ci-only","component_id":"realism-0.9.5-"+digest(target)[:12],"default_enabled":False,"app_id":"292030","preview":"sdr-rgba8-dx12-color-only","requires_external_fg_off":True,"hud_protection_verified":False,"upstream_commit":PIN,
              "experiment_commit":git(HERE,"rev-parse","HEAD").decode().strip(),
              "dll_sha256":digest(target),"source_sha256":digest(source),
              "source_entries":len(paths),"device_tested":False,"installation_approved":False}
    axial=root/"OptiScaler/inputs/realism-kernel/embedded-axial-candidate.h"
    if axial.is_file():
        manifest["axial_sdr_candidate"]={"embedded_header_sha256":digest(axial),"model_sha256":"09e403fb1362bf742f32ce96c5d960626c03760789fd18a9afa54f40d2e3ef38","default_enabled":False,"explicit_flag":"DECKBILD_REALISM_AXIAL_SDR","hdr_supported":False}
    hdr=root/"OptiScaler/inputs/realism-kernel/embedded-hdr-direct.h"
    if hdr.is_file():
        if not axial.is_file():raise ValueError("dual candidate requires both kernels")
        manifest["dual_model_candidate"]={"hdr_header_sha256":digest(hdr),"hdr_model_sha256":"fd70aa9af297b8ed9016585f40f2b74d02aa4698350327a9a21a74740f41782f",
            "sdr_model_sha256":"09e403fb1362bf742f32ce96c5d960626c03760789fd18a9afa54f40d2e3ef38","default_enabled":False,"explicit_flag":"DECKBILD_REALISM_AUTO_MODEL","hdr_quality_approved":False,"fg_supported":False}
    (dest/"candidate.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    (dest/"README.txt").write_text(
        "Experimental CI artifact, not an approved installer. Do not replace a working DLL. "
        "Contains the exact patched upstream tracked files, recursive submodule files and build procedure. "
        "Upstream license and third-party notices remain applicable. Requires explicit SDR test, FG off, possible HUD color changes accepted. Device and rollback tests pending.\n",
        encoding="utf-8")
    print(json.dumps(manifest))
    print("candidate_manifest_sha256="+digest(dest/"candidate.json"))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("checkout",type=pathlib.Path)
    p.add_argument("dll",type=pathlib.Path)
    p.add_argument("output",type=pathlib.Path)
    a=p.parse_args();package(a.checkout,a.dll,a.output)
