"""Qualify native stage timing only after exact reference FSR parity.

No physical GPU approval. Per-stage instrumentation can perturb timings.
"""
import json,math,re,subprocess,sys
from pathlib import Path
root=Path(sys.argv[1]).resolve();original=Path(sys.argv[2]).resolve()
comparison=Path(__file__).with_name("verify-native-fusion-comparison.py")
subprocess.run([sys.executable,str(comparison),str(root),str(original)],check=True)
p=json.loads((root/"fusion-comparison.json").read_text())
assert p["status"]=="passed" and len(p["comparisons"])==9 and all(c["bit_exact"] for c in p["comparisons"])
report=dict(schema="native-v11-stage-timing-review-v1",status="pending",fixture_only=True,runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False,stage_names=["history","input_pack","stem","residual_1","residual_2","rgb_head","compose"],parity=p["comparisons"],receipts={})
def save():(root/"stage-timing-review.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
try:
    for variant in ("baseline","fused"):
        for mode in ("bypass","limit","probe"):
            s=(root/variant/mode/"stdout.log").read_text(errors="replace")
            exports=re.findall(r"^NATIVE_TIMING_EXPORT present=([01])\s*$",s,re.M)
            assert exports==[str(int(variant=="fused"))],(variant,mode,"export marker")
            rows=re.findall(r"^NATIVE_STAGE_TIMING frame=(\d+) generation=(\d+) ticks=(\d+) frequency=(\d+) stages=([0-9,]+) guards=passed\s*$",s,re.M)
            expected=variant=="fused" and mode!="bypass"
            assert len(rows)==int(expected) and s.count("NATIVE_STAGE_TIMING ")==int(expected),"receipt count"
            if expected:
                f,g,t,h=map(int,rows[0][:4]);stages=[int(x) for x in rows[0][4].split(",")]
                assert f==0 and g>0 and 0<t<2**64 and 0<h<2**64 and len(stages)==7 and sum(stages)==t
                active=p["variants"][variant]["modes"][mode][f]
                ms=1000*t/h;assert math.isfinite(ms) and ms>0 and active["cost_valid"]=="1"
                assert abs(float(active["cost_ms"])-ms)<=max(.01,ms*1e-5),"original total mismatch"
                report["receipts"][mode]=dict(frame=f,generation=g,ticks=t,frequency=h,stage_ticks=stages,model_ms=ms,stage_ms=[1000*x/h for x in stages],guards_passed=True)
    assert set(report["receipts"])=={"limit","probe"}
    report["status"]="passed";save()
    print("NATIVE_STAGE_TIMING_PARITY_PASS",json.dumps(report,allow_nan=False),flush=True)
except Exception:
    report["status"]="failed";save();raise
