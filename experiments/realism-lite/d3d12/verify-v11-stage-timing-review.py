"""Compare exact baseline and fused real D3D12/FSR fixture, never a game benchmark."""
import hashlib,json,re,subprocess,sys
from pathlib import Path
import numpy as np
baseline,fused,loader,out=map(lambda x:Path(x).resolve(),sys.argv[1:5])
w,h,ow,oh=map(int,sys.argv[5:9])
variant="stage-timing"
assert (w,h,ow,oh) in ((853,533,1280,800),(747,720,1120,1080),(1067,600,1600,900))
out.mkdir(parents=True,exist_ok=False)
report={"schema":"v11-stage-timing-review-v1","candidate":variant,"fixture_only":True,"runtime_approved":False,"physical_game_approved":False,
        "render":[w,h],"output":[ow,oh],"status":"pending","runs":{},"comparisons":[],
        "reference":"qualified-fused-v11","additional_removed_dispatches":0}
def save(): (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
save()
try:
    for label,exe in (("baseline",baseline),("fused",fused)):
        for mode in ("bypass","off","on"):
            key=label+"-"+mode
            p=subprocess.run([str(exe),str(loader),str(out/key),str(w),str(h),str(ow),str(oh),mode],capture_output=True,text=True,timeout=600)
            print(p.stdout,flush=True);print(p.stderr,flush=True)
            assert p.returncode==0,(key,p.returncode)
            assert f"ALPHA_SEQUENCE_PASS mode={mode} frames=3 fixture_only=1 runtime_approved=0" in p.stdout
            lines=re.findall(r"^ALPHA_FRAME (.*)$",p.stdout,re.M)
            assert len(lines)==3
            data=[dict(kv.split("=",1) for kv in line.split()) for line in lines]
            assert [int(r["frame"]) for r in data]==list(range(3))
            assert all(r["provider_calls"]==r["retired"]=="1" and r["native_formats"]=="10,19,34,10" and r["motion_flags"]=="37" for r in data)
            assert all(r["model_recorded"]==r["alpha_restored"]==r["cost_valid"]==str(int(mode!="bypass")) for r in data)
            if mode!="bypass":
                assert [int(r["scratch_reuses"]) for r in data]==[0,1,2]
                assert [int(r["history_reuses"]) for r in data]==[0,0,1]
                assert all(int(r["cost_frame"])==i and np.isfinite(float(r["cost_ms"])) and float(r["cost_ms"])>0 for i,r in enumerate(data))
            if label=="fused":
                for r in data:
                    stages=[int(x) for x in r["stage_ticks"].split(",")]
                    ticks=int(r["cost_ticks"]);freq=int(r["cost_frequency"])
                    assert len(stages)==7 and all(t>=0 for t in stages) and sum(stages)==ticks
                    if mode=="bypass":assert ticks==freq==0
                    else:
                        assert freq>0 and ticks>0
                        assert abs(float(r["cost_ms"])-1000*ticks/freq)<=max(.01,1000*ticks/freq*1e-5)
                report["stage_names"]=["history","input_pack","stem","residual_1","residual_2","rgb_head","compose"]
            report["runs"][key]=data;save()
    for i in range(3):
        frames={}
        for key in report["runs"]:
            p=out/f"{key}-{i}.f32";assert p.stat().st_size==ow*oh*16
            a=np.fromfile(p,dtype="<f4").reshape(oh,ow,4)
            assert np.isfinite(a).all() and np.any(a[...,:3]>0)
            frames[key]=a
        ref=frames["baseline-bypass"]
        for key in ("baseline-off","fused-bypass","fused-off"):
            assert frames[key].tobytes()==ref.tobytes(),(i,key,"FSR bypass/control changed")
        a,b=frames["baseline-on"],frames["fused-on"]
        d=np.abs(a[...,:3]-b[...,:3])
        changed=int(np.any(a[...,:3]!=b[...,:3],axis=-1).sum())
        assert np.any(np.abs(a[...,:3]-ref[...,:3])>1e-4),"baseline model inactive"
        assert np.any(np.abs(b[...,:3]-ref[...,:3])>1e-4),"fused model inactive"
        report["comparisons"].append({"frame":i,"control_bit_exact":True,"active_bit_exact":a.tobytes()==b.tobytes(),
             "active_different_pixels":changed,"max_rgb_delta":float(d.max()),"mean_rgb_delta":float(d.mean()),
             "baseline_sha256":hashlib.sha256(a.tobytes()).hexdigest(),"fused_sha256":hashlib.sha256(b.tobytes()).hexdigest()})
        save()
    assert all(r["active_bit_exact"] for r in report["comparisons"]),"active output parity not exact; review only"
    report["status"]="passed";save()
    print("V11_STAGE_TIMING_REVIEW_PASS",json.dumps(report,allow_nan=False),flush=True)
except Exception as e:
    report["status"]="failed";report["failure"]=str(e);save();raise
finally:
    for p in out.glob("*.f32"):p.unlink()
