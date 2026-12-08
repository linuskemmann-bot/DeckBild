"""Verify native DLL fusion against exact qualified original with same caller.
Software fixtures only; no physical GPU or runtime approval.
"""
import hashlib,json,subprocess,sys
from pathlib import Path
root=Path(sys.argv[1]).resolve();verifier=Path(sys.argv[2]).resolve()
modes=("bypass","limit","probe")
def check(ok,why):
    if not ok:raise ValueError(why)
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
report=dict(schema="native-v11-fusion-review-v1",status="pending",fixture_only=True,runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False,comparisons=[],variants={})
def save():
    (root/"fusion-comparison.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
try:
    hashes={}
    for variant in ("baseline","fused"):
        for mode in modes:
            for i in range(3):
                p=root/variant/mode/f"out-{i}.f32"
                check(p.stat().st_size==1280*800*16,"invalid frame length")
                hashes[variant,mode,i]=digest(p)
    for variant in ("baseline","fused"):
        p=root/variant
        subprocess.run([sys.executable,str(verifier),str(p)],check=True)
        r=json.loads((p/"report.json").read_text())
        check(r["status"]=="passed" and r["runtime_approved"] is False and r["physical_game_approved"] is False,"native review not qualified")
        check(all(a["vendor"]==65541 and a["device"]==0 for a in r["adapters"].values()),"expected isolated llvmpipe")
        report["variants"][variant]=r
    check(report["variants"]["baseline"]["adapters"]==report["variants"]["fused"]["adapters"],"different adapters")
    for mode in modes:
        for i in range(3):
            a,b=(hashes[v,mode,i] for v in ("baseline","fused"))
            report["comparisons"].append(dict(mode=mode,frame=i,bit_exact=a==b,baseline_sha256=a,fused_sha256=b))
    check(all(c["bit_exact"] for c in report["comparisons"]),"native FSR output parity differs")
    report["status"]="passed";save()
    print("NATIVE_FUSION_PARITY_PASS",json.dumps(report,allow_nan=False),flush=True)
except Exception:
    report["status"]="failed";save();raise
finally:
    for p in root.glob("*/*/*.f32"):p.unlink()
