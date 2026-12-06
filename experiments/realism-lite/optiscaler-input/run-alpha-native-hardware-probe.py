"""Explicit standalone candidate-GPU probe. Never install into a game directory.

Use a Steam Deck desktop terminal with the package copied to a new directory.
No game launch, no network requests, no automatic uploads. Fresh prefixes only.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

def require(ok,why):
    if not ok:
        raise RuntimeError(why)
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proton",type=Path,required=True,help="installed Proton executable, not a game")
    parser.add_argument("--steam-root",type=Path,required=True,help="Steam client installation directory")
    parser.add_argument("--output",type=Path,required=True,help="new absolute results directory, outside game directories")
    args=parser.parse_args()
    package=Path(__file__).resolve().parent
    proton=args.proton.resolve(strict=True)
    steam=args.steam_root.resolve(strict=True)
    target=args.output.resolve()
    require(sys.platform=="linux" and proton.is_file() and os.access(proton,os.X_OK),"Linux and executable Proton required")
    require((steam/"steamapps").is_dir(),"Steam client root")
    require(args.output.is_absolute() and not target.exists(),"new absolute results directory required")
    require(not any(x.lower() in ("steamapps","compatdata","common") for x in target.parts),"never run inside Steam game/prefix folders")
    require(target!=package and package not in target.parents,"separate results directory required")
    meta=json.loads((package/"package-manifest.json").read_text())
    require(meta["schema"]=="native-alpha-hardware-review-package-v1" and meta["runtime_approved"] is False,"review-only package required")
    files=meta["files"]
    require(isinstance(files,dict) and files,"manifest missing")
    for rel,sha in files.items():
        p=package/rel
        require(not Path(rel).is_absolute() and p.resolve().is_relative_to(package) and p.is_file() and digest(p)==sha,"package file integrity: "+rel)
    vulkan=shutil.which("vulkaninfo")
    require(vulkan is not None,"vulkaninfo required for independent adapter context")
    target.mkdir(mode=0o700,parents=False)
    env={k:v for k,v in os.environ.items() if not k.startswith(("PROTON_","STEAM_COMPAT_","DXVK_","VKD3D_","VK_","MESA_","WINE","DECKBILD_"))}
    for key in ("SteamAppId","SteamGameId","SteamOverlayGameId","LD_PRELOAD","LD_LIBRARY_PATH","AMD_VULKAN_ICD","DRI_PRIME"):
        env.pop(key,None)
    with (target/"vulkan-summary.txt").open("w") as f:
        subprocess.run([vulkan,"--summary"],env=env,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=60)
    # Independent host context, not attestation of the exact selected device.
    pci=[]
    for p in Path("/sys/bus/pci/devices").glob("*"):
        try:
            if (p/"vendor").read_text().strip()=="0x1002" and (p/"class").read_text().strip().startswith("0x03"):
                pci.append({"vendor":(p/"vendor").read_text().strip(),"device":(p/"device").read_text().strip()})
        except OSError:
            pass
    require(pci,"no AMD graphics PCI device observed")
    (target/"host-context.json").write_text(json.dumps({"amd_display_pci":pci,"physical_hardware_attested":False,
        "package_manifest_sha256":digest(package/"package-manifest.json"),"proton_path":str(proton)},indent=2)+"\n")
    for mode in ("bypass","probe"):
        run=target/mode
        shutil.copytree(package/"fixture",run)
        prefix=target/("prefix-"+mode)
        prefix.mkdir(mode=0o700)
        launch={**env,"STEAM_COMPAT_DATA_PATH":str(prefix),"STEAM_COMPAT_CLIENT_INSTALL_PATH":str(steam),
                "STEAM_COMPAT_INSTALL_PATH":str(run),"SteamAppId":"0","SteamGameId":"0",
                "WINEDLLOVERRIDES":"dxgi,d3d12,d3d12core=n,b",
                "DECKBILD_REALISM_SUBMIT_OBSERVE":"0","DECKBILD_REALISM_LIVE_READBACK":"0"}
        start=time.monotonic()
        with (run/"stdout.log").open("wb") as f:
            subprocess.run([str(proton),"run",str(run/"alpha-native-owner.exe"),
                            "Z:"+str(run/"amd_fidelityfx_loader_dx12.dll"),"out","853","533","1280","800",mode],
                           cwd=run,env=launch,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=300)
        (run/"elapsed-seconds.txt").write_text(str(time.monotonic()-start)+"\n")
    subprocess.run([sys.executable,str(package/"verify-alpha-native-hardware-probe.py"),str(target)],check=True)
    print("Controlled probe complete. No game or runtime approval. Results remain local:",target)
if __name__=="__main__":
    main()
