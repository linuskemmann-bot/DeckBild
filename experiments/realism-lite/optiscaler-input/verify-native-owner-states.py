"""Verify optimized native DLL with all owner read-state variants.

Compare actual complete FSR outputs against the previously qualified optimized
DLL. Only controlled fixtures, no physical GPU or actual game approval.
"""
import hashlib,json,subprocess,sys
from pathlib import Path
root=Path(sys.argv[1]).resolve();verifier=Path(sys.argv[2]).resolve()
variants={"baseline":"legacy","legacy":"legacy","combined":"combined","mixed":"mixed"}
modes=("bypass","limit","probe")
def check(ok,why):
    if not ok:raise ValueError(why)
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
report=dict(schema="native-v11-owner-state-review-v1",status="pending",fixture_only=True,runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False,comparisons=[],variants={})
def save():(root/"owner-state-comparison.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
try:
    hashes={}
    for variant,state in variants.items():
        p=root/variant
        for mode in modes:
            for i in range(3):
                frame=p/mode/f"out-{i}.f32"
                check(frame.stat().st_size==1280*800*16,"invalid frame length")
                hashes[variant,mode,i]=digest(frame)
        subprocess.run([sys.executable,str(verifier),str(p)],check=True)
        r=json.loads((p/"report.json").read_text())
        check(r["status"]=="passed" and r["runtime_approved"] is False and r["physical_game_approved"] is False,"native review not qualified")
        check(all(a["vendor"]==65541 and a["device"]==0 for a in r["adapters"].values()),"expected isolated llvmpipe")
        for mode,rows in r["modes"].items():
            for i,row in enumerate(rows):
                inputs=[12 if state=="combined" or (state=="mixed" and c==i) else 4 for c in range(3)]
                output=12 if state=="combined" or (state=="mixed" and i==1) else 2
                check(row["owner_states"]==state and row["input_states"]==",".join(map(str,inputs)) and int(row["output_state"])==output,"owner state receipt")
        report["variants"][variant]=r
    for variant in ("legacy","combined","mixed"):
        check(report["variants"]["baseline"]["adapters"]==report["variants"][variant]["adapters"],"different adapters")
        for mode in modes:
            for i in range(3):
                a,b=(hashes[v,mode,i] for v in ("baseline",variant))
                report["comparisons"].append(dict(variant=variant,mode=mode,frame=i,bit_exact=a==b,baseline_sha256=a,candidate_sha256=b))
    check(len(report["comparisons"])==27 and all(c["bit_exact"] for c in report["comparisons"]),"native FSR output parity differs")
    report["status"]="passed";save()
    print("NATIVE_OWNER_STATE_PARITY_PASS",json.dumps(report,allow_nan=False),flush=True)
except Exception:
    report["status"]="failed";save();raise
finally:
    for p in root.glob("*/*/*.f32"):p.unlink()
