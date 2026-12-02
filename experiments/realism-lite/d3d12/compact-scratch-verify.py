"""Phase 11: exact frozen model, baseline vs compact scratch, independent CPU checks."""
import argparse, json
from pathlib import Path
import importlib.util
spec=importlib.util.spec_from_file_location("risk_guard_d3d12",Path(__file__).with_name("risk-guard-d3d12.py"))
if spec is None or spec.loader is None:
    raise RuntimeError("Cannot load pinned D3D12 verifier")
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
run,sha=module.run,module.sha

EXPECTED = "02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"
def main():
    p=argparse.ArgumentParser()
    for name in ("factory","exe","out"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    matches=[f for f in a.factory.rglob("*.npz") if sha(f)==EXPECTED]
    assert len(matches)==1, matches
    a.out.mkdir(parents=True,exist_ok=False)
    for name,compact in (("baseline",False),("compact",True)):
        run(matches[0],a.exe,a.out/name,"blend-0.125",(1,4),EXPECTED,compact)
    checked=[]
    for case in ("fractional","reset"):
        for suffix in ("pack","on","off","linear","linear-off","linear-invalid"):
            name=f"{case}-actual-{suffix}.f32"
            assert (a.out/"baseline"/name).read_bytes()==(a.out/"compact"/name).read_bytes(),name
            checked.append(name)
    old=json.loads((a.out/"baseline"/"report.json").read_text())
    new=json.loads((a.out/"compact"/"report.json").read_text())
    key="guarded_pooled_pack_scratch_proxy_linear_output"
    b=old["logical_800p_bytes"][key]; c=new["logical_800p_bytes"][key]
    assert (b,c,b-c)==(105472000,89088000,16384000)
    report={"runtime_approved":False,"physical_gpu_measurement":False,"model_sha256":EXPECTED,
            "exact_readbacks":checked,"logical_800p_bytes_before":b,"logical_800p_bytes_after":c,
            "logical_bytes_saved":b-c,"scratch_planes_before":3,"scratch_planes_after":2}
    (a.out/"compact-report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("compact_scratch_json="+json.dumps(report))
if __name__=="__main__":
    main()
