"""Build the standalone probe only after successful full sequence CI."""
import argparse,hashlib,json,os,shutil,zipfile
from pathlib import Path
import numpy as np
MODEL="02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"
def main():
    a=argparse.ArgumentParser()
    for n in ('evidence','exe','out'):a.add_argument(n,type=Path)
    p=a.parse_args();root=Path(__file__).resolve().parent
    report=json.loads((p.evidence/'sequence-report.json').read_text())
    assert report['status']=='passed' and report['model_sha256']==MODEL
    assert all(report['same_list'][m]['exact_owner_receipts']==6 and all(f['bit_exact'] for f in report['same_list'][m]['frames']) for m in ('on','off'))
    assert report['true_bypass']['model_dispatches']==0
    p.out.mkdir(parents=True,exist_ok=False);data=p.out/'data';data.mkdir()
    shutil.copyfile(p.exe,p.out/'direct-fsr.exe')
    for n in ('standalone-fsr-test.py','runway-scene-pool.hlsl','runway-cnn.hlsl','runway-linear-texture.hlsl','scene-linear-compose.hlsl','runway-texture-read.hlsl'):
        shutil.copyfile(root/n,p.out/n)
    shutil.copyfile(p.evidence/'weights.f32',data/'weights.f32')
    for i in range(6):
        for suffix in ('color','depth','motion'):
            n=f'frame-{i}-{suffix}.f32';shutil.copyfile(p.evidence/n,data/n)
    old=np.fromfile(data/'frame-0-color.f32','<f4').reshape(64,96,4);old[...,:3]*=.25
    old.tofile(data/'frame-0-old-color.f32');shutil.copyfile(data/'frame-0-depth.f32',data/'frame-0-old-depth.f32')
    (p.out/'README.txt').write_text("""Standalone DeckBild FSR compatibility experiment. NOT an installer, game plugin, performance benchmark or DLSS 5 replacement.
On Windows with AMD hardware and Python 3.10+:
  python standalone-fsr-test.py --fetch-sdk --out test-results
On SteamOS desktop with Python 3.10+ and an installed Proton:
  python3 standalone-fsr-test.py --fetch-sdk --proton "/absolute/path/to/Proton/proton" --out test-results
Specify --steam-root if your Steam root differs. The runner creates a separate Proton prefix in the new output directory, never touches game prefixes or installs a plugin. Fetch mode downloads two official AMD SDK binaries at the pinned revision and verifies SHA256. Alternatively supply --sdk-dir for the exact files. No AMD binaries are bundled.
The six-frame 96x64 -> 192x128 test checks hardware-reported AMD adapter identity, real FSR 3.1.6, same-list vs two-list output and true bypass parity on the same device. No GPU performance, live game, HUD or visual-quality approval; Proton/Steam Deck compatibility is not yet demonstrated. If a test fails, report.json and logs remain local. No automatic upload.
""",encoding='utf-8')
    files={f.relative_to(p.out).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(p.out.rglob('*')) if f.is_file()}
    manifest={'source_commit':os.environ['GITHUB_SHA'],'model_sha256':MODEL,'runtime_approved':False,'files':files}
    (p.out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
if __name__=='__main__':main()
