"""Phase 13: isolated typed scene output, exact frozen-model parity."""
import argparse,importlib.util,json
from pathlib import Path
spec=importlib.util.spec_from_file_location("risk_guard_d3d12",Path(__file__).with_name("risk-guard-d3d12.py"))
if spec is None or spec.loader is None:raise RuntimeError("Missing verifier")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
EXPECTED="02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"
def main():
    p=argparse.ArgumentParser()
    for name in ("factory","exe","out"):p.add_argument(name,type=Path)
    p.add_argument("--queued",action="store_true")
    a=p.parse_args()
    matches=[f for f in a.factory.rglob("*.npz") if m.sha(f)==EXPECTED]
    assert len(matches)==1
    m.run(matches[0],a.exe,a.out,"blend-0.125",(1,4),EXPECTED,True,True,a.queued)
    report=json.loads((a.out/"report.json").read_text())
    assert len(report["cases"])==2 and report["texture_handoff"]
    for c in report["cases"]:
        assert all(c["scene_linear"][k] for k in ("typed_texture_readback_exact","source_unchanged","texture_off_exact","texture_invalid_exposure_exact"))
    if a.queued:
        assert report["queued_handoff"] and all(c["scene_linear"]["queued_downstream_exact"] for c in report["cases"])
    report.update({"actual_downstream_fsr":False,"actual_game_route":False,"texture_format":"RGBA32F","stand_in_consumer":True})
    (a.out/"texture-report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("texture_handoff_json="+json.dumps(report))
if __name__=="__main__":main()
