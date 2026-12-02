"""Actual upstream FSR test with finite, independently verified model output.
The model output is read back and re-uploaded into a fresh SDK context: not a
zero-copy or live route, and not a temporal quality or performance benchmark.
"""
import argparse,hashlib,importlib.util,json,subprocess
from pathlib import Path
import numpy as np
spec=importlib.util.spec_from_file_location("risk_guard_d3d12",Path(__file__).with_name("risk-guard-d3d12.py"))
if spec is None or spec.loader is None:raise RuntimeError("Missing verifier")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
EXPECTED="02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"
def main():
    a=argparse.ArgumentParser()
    for n in ("factory","model_exe","fsr_exe","loader","out"):a.add_argument(n,type=Path)
    p=a.parse_args();matches=[f for f in p.factory.rglob("*.npz") if m.sha(f)==EXPECTED]
    assert len(matches)==1
    p.out.mkdir(parents=True,exist_ok=False)
    model=p.out/"model"
    m.run(matches[0],p.model_exe,model,"blend-0.125",(1,4),EXPECTED,True,True,False,True)
    base=model/"fsr-clean";actual=model/"fsr-clean-actual"
    original=Path(str(base)+"-color.f32");off=Path(str(actual)+"-texture-off.f32");on=Path(str(actual)+"-texture.f32")
    assert original.read_bytes()==off.read_bytes() and original.read_bytes()!=on.read_bytes()
    sdk=p.loader.resolve().parent
    provider=sdk/"amd_fidelityfx_upscaler_dx12.dll"
    report={"runtime_approved":False,"actual_game_route":False,"zero_copy":False,"physical_gpu_measurement":False,
            "model_sha256":EXPECTED,"provider_requested":"3.1.5","sdk_binaries_sha256":{f.name:m.sha(f) for f in (p.loader.resolve(),provider)},
            "status":"pending","runs":[]}
    def save():
        (p.out/"actual-fsr-report.json").write_text(json.dumps(report,indent=2)+"\n")
    save()
    for label,source in (("original",original),("model-off",off),("model-on",on)):
        target=p.out/(label+".f32")
        try:
            r=subprocess.run([str(p.fsr_exe.resolve()),str(p.loader.resolve()),str(source.resolve()),str(Path(str(base)+"-depth.f32").resolve()),str(Path(str(base)+"-motion.f32").resolve()),str(target.resolve()),"96","64"],capture_output=True,text=True,timeout=120)
            print(r.stdout,flush=True);print(r.stderr,flush=True)
            row={"label":label,"returncode":r.returncode,"stdout":r.stdout,"stderr":r.stderr}
            report["runs"].append(row);save()
            if r.returncode or "actual_fsr_status=dispatched provider=3.1.5" not in r.stdout:
                report["status"]="backend_not_verified";save();raise RuntimeError("Actual SDK dispatch not verified")
        except subprocess.TimeoutExpired:
            report["status"]="backend_timeout";save();raise
    x,y,z=[np.fromfile(p.out/(name+".f32"),"<f4").reshape(128,192,4) for name in ("original","model-off","model-on")]
    assert all(np.isfinite(v).all() and np.any(v[...,:3]>0) for v in (x,y,z))
    offerr=float(np.max(np.abs(x-y)));delta=np.abs(x[...,:3]-z[...,:3])
    report.update({"status":"dispatched","off_max_abs_error":offerr,"on_max_rgb_delta":float(delta.max()),"on_mean_rgb_delta":float(delta.mean()),
                   "changed_output_pixels":int(np.any(delta>2e-5,axis=-1).sum()),"output_extent":[192,128]})
    save()
    assert offerr<=2e-5 and report["changed_output_pixels"]>0
    report["status"]="passed";save()
    print("actual_fsr_json="+json.dumps(report))
if __name__=="__main__":main()
