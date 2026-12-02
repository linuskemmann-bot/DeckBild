"""Actual frozen-model -> official FSR direct GPU route.
The separately executed reference intentionally uses CPU readback/reupload;
the direct test has no intermediate copy, map, upload or CPU wait.
"""
import argparse,json,subprocess,sys
from pathlib import Path
import numpy as np
EXPECTED="02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"
def main():
    a=argparse.ArgumentParser()
    for n in ("factory","model_exe","fsr_exe","direct_exe","loader","out"):a.add_argument(n,type=Path)
    p=a.parse_args();p.out.mkdir(parents=True,exist_ok=False)
    reference=p.out/"reference"
    subprocess.run([sys.executable,str(Path(__file__).with_name("actual-fsr-verify.py")),str(p.factory),str(p.model_exe),str(p.fsr_exe),str(p.loader),str(reference)],check=True,timeout=420)
    ref=json.loads((reference/"actual-fsr-report.json").read_text())
    assert ref["status"]=="passed" and ref["model_sha256"]==EXPECTED
    model=reference/"model"
    base=model/"fsr-clean"
    report={"runtime_approved":False,"actual_game_route":False,"physical_gpu_measurement":False,"model_sha256":EXPECTED,
            "provider":"3.1.6","reference_report":ref,"status":"pending","runs":[]}
    def save():(p.out/"direct-fsr-report.json").write_text(json.dumps(report,indent=2)+"\n")
    save()
    for mode in ("off","on"):
        prefix=p.out/("direct-"+mode)
        r=subprocess.run([str(p.direct_exe.resolve()),str(base.resolve()),str((model/"weights.f32").resolve()),str(prefix.resolve()),"96","64","1","pooled","1","4","guard-compact-texture-queued",str(p.loader.resolve()),mode],capture_output=True,text=True,timeout=120)
        print(r.stdout,flush=True);print(r.stderr,flush=True)
        row={"mode":mode,"returncode":r.returncode,"stdout":r.stdout,"stderr":r.stderr}
        report["runs"].append(row);save()
        marker=f"direct_fsr_status=dispatched provider=3.1.6 id=17700776140660019206 on={int(mode=='on')} producer_fence=1 consumer_fence=2 intermediate_readbacks=0 intermediate_uploads=0 no_intermediate_cpu_wait=1"
        assert r.returncode==0 and marker in r.stdout
        assert sorted(f.name for f in p.out.glob(prefix.name+"-*.f32"))==[prefix.name+"-queued-upscale.f32"]
        data=np.fromfile(str(prefix)+"-queued-upscale.f32","<f4").reshape(128,192,4)
        expected=np.fromfile(reference/("model-"+mode+".f32"),"<f4").reshape(128,192,4)
        assert np.isfinite(data).all() and np.any(data[...,:3]>0)
        error=float(np.max(np.abs(data-expected)))
        row.update({"reference_max_abs_error":error,"bit_exact":data.tobytes()==expected.tobytes()})
        save();assert error<=2e-5
    x,y=[np.fromfile(str(p.out/("direct-"+mode))+"-queued-upscale.f32","<f4").reshape(128,192,4) for mode in ("off","on")]
    delta=np.abs(x[...,:3]-y[...,:3]);changed=int(np.any(delta>2e-5,axis=-1).sum())
    assert changed>0
    report.update({"status":"passed","direct_gpu_texture":True,"intermediate_readbacks":0,"intermediate_uploads":0,
                   "intermediate_cpu_waits":0,"output_extent":[192,128],"changed_pixels":changed,
                   "on_max_rgb_delta":float(delta.max()),"on_mean_rgb_delta":float(delta.mean())})
    save();print("direct_fsr_json="+json.dumps(report))
if __name__=="__main__":main()
