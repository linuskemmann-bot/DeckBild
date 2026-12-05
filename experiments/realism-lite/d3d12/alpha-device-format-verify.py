"""Verify actual GPU output and restore across the three device-shaped profiles.
Test fixture contents only, no game approval or raw artifact export."""
import hashlib,json,re,subprocess,sys
from pathlib import Path
import numpy as np
exe,loader,out=map(lambda x:Path(x).resolve(),sys.argv[1:4])
w,h,ow,oh=map(int,sys.argv[4:8])
assert (w,h,ow,oh) in ((853,533,1280,800),(747,720,1120,1080),(1067,600,1600,900))
out.mkdir(parents=True,exist_ok=False)
report={"schema":"runway-alpha-device-format-v1","fixture_only":True,"runtime_approved":False,"physical_game_approved":False,"render":[w,h],"output":[ow,oh],"model_sha256":"7a85d6e10f7d209423493a2b4bd6cf7f44882e5cc6656c10023bf84a2e43c671","modes":{},"status":"pending"}
def save(): (out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
save()
try:
    for mode in ("bypass","guard","off","on","limit","zero"):
        p=subprocess.run([str(exe),str(loader),str(out/mode),str(w),str(h),str(ow),str(oh),mode],capture_output=True,text=True,timeout=600)
        print(p.stdout,flush=True);print(p.stderr,flush=True)
        assert p.returncode==0,(mode,p.returncode)
        assert f"ALPHA_SEQUENCE_PASS mode={mode} frames=3 fixture_only=1 runtime_approved=0" in p.stdout
        lines=re.findall(r"^ALPHA_FRAME (.*)$",p.stdout,re.M)
        assert len(lines)==3
        data=[dict(kv.split("=",1) for kv in line.split()) for line in lines]
        assert [int(r["frame"]) for r in data]==list(range(3))
        assert [int(r["reset"]) for r in data]==[1,0,1]
        assert all(r["native_formats"]=="10,19,34,10" and r["motion_flags"]=="37" and r["retired"]=="1" and r["render"]==f"{w}x{h}" and r["output"]==f"{ow}x{oh}" for r in data)
        assert all(r["provider_calls"]=="1" and float(r["world_scale"])==(0 if mode=="zero" else 1) for r in data)
        if mode in ("bypass","guard"):
            assert all(r["scratch_reuses"]==r["history_reuses"]==r["model_recorded"]==r["alpha_restored"]==r["model_initialized"]==r["cost_valid"]=="0" for r in data)
        elif mode=="limit":
            assert [r["model_recorded"] for r in data]==["1","0","0"]
            assert [r["alpha_restored"] for r in data]==["1","0","0"]
            assert all(r["model_initialized"]==r["cost_valid"]=="1" and r["cost_frame"]=="0" and float(r["cost_ms"])>2 for r in data)
            assert len({r["cost_ms"] for r in data})==1
        else:
            assert all(r["model_recorded"]==r["alpha_restored"]==r["model_initialized"]==r["cost_valid"]=="1" and int(r["cost_frame"])==i and float(r["cost_ms"])>0 for i,r in enumerate(data))
            assert [int(r["scratch_reuses"]) for r in data]==[0,1,2]
            assert [int(r["history_reuses"]) for r in data]==[0,0,1]
        report["modes"][mode]=data;save()
    # The limit path intentionally changes FSR history at frame zero; later
    # outputs need not equal an all-original temporal sequence.
    for i in range(3):
        p=out/f"limit-{i}.f32";assert p.stat().st_size==ow*oh*16
        assert np.isfinite(np.fromfile(p,dtype="<f4")).all()
    changes=[]
    for i in range(3):
        frames={}
        for mode in ("bypass","guard","off","on","zero"):
            p=out/f"{mode}-{i}.f32";assert p.stat().st_size==ow*oh*16
            a=np.fromfile(p,dtype="<f4").reshape(oh,ow,4)
            assert np.isfinite(a).all() and np.any(a[...,:3]>0)
            frames[mode]=a
        assert frames["bypass"].tobytes()==frames["off"].tobytes(),"model-off changed official FSR output"
        assert frames["bypass"].tobytes()==frames["guard"].tobytes(),"budget bypass changed official FSR output"
        assert frames["on"].tobytes()==frames["zero"].tobytes(),"FSR3.1.6 zero world-scale convention changed model output"
        d=np.abs(frames["on"][...,:3]-frames["bypass"][...,:3])
        count=int(np.any(d>1e-4,axis=-1).sum())
        assert count>0,"trained model did not change output"
        changes.append({"frame":i,"off_bit_exact":True,"budget_bypass_bit_exact":True,"zero_scale_bit_exact":True,"on_changed_pixels":count,"max_delta":float(d.max()),"mean_delta":float(d.mean())})
    report["changes"]=changes;report["status"]="passed";save()
    print("ALPHA_DEVICE_FORMAT_PASS",json.dumps(report),flush=True)
finally:
    for p in out.glob("*.f32"):p.unlink()
