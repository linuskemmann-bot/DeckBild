"""Compare owner-declared actual D3D12 source states with identical FSR inputs.

Signed FSR 3.1.6, controlled WARP renderer only; no title-specific ownership or
physical hardware admission is inferred. No raw image export.
"""
import json,os,re,subprocess,sys
from pathlib import Path
import numpy as np
exe,loader,out=map(lambda x:Path(x).resolve(),sys.argv[1:4])
w,h,ow,oh=map(int,sys.argv[4:8])
assert (w,h,ow,oh) in ((853,533,1280,800),(747,720,1120,1080),(1067,600,1600,900))
out.mkdir(parents=True,exist_ok=False)
report=dict(schema="v11-owner-read-state-review-v1",fixture_only=True,runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False,render=[w,h],output=[ow,oh],status="pending",runs={},comparisons=[])
def save():(out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
save()
try:
    for variant in ("legacy","combined","mixed"):
        for mode in ("bypass","off","on"):
            key=variant+"-"+mode
            env=dict(os.environ,DECKBILD_FIXTURE_READ_STATES=variant)
            p=subprocess.run([str(exe),str(loader),str(out/key),str(w),str(h),str(ow),str(oh),mode],env=env,capture_output=True,text=True,timeout=600)
            print(p.stdout,flush=True);print(p.stderr,flush=True)
            assert p.returncode==0,(key,p.returncode)
            assert f"ALPHA_SEQUENCE_PASS mode={mode} frames=3 fixture_only=1 runtime_approved=0" in p.stdout
            lines=re.findall(r"^ALPHA_FRAME (.*)$",p.stdout,re.M);assert len(lines)==3
            rows=[dict(x.split("=",1) for x in line.split()) for line in lines]
            for i,r in enumerate(rows):
                states=[12 if variant=="combined" or (variant=="mixed" and c==i) else 4 for c in range(3)]
                output=12 if variant=="combined" or (variant=="mixed" and i==1) else 2
                assert r["owner_states"]==variant and r["input_states"]==",".join(map(str,states)) and int(r["output_state"])==output
                assert int(r["frame"])==i and int(r["reset"])==int(i!=1)
                assert r["native_formats"]=="10,19,34,10" and r["motion_flags"]=="37"
                assert r["render"]==f"{w}x{h}" and r["output"]==f"{ow}x{oh}"
                assert r["provider_calls"]==r["retired"]=="1"
                assert r["model_recorded"]==r["alpha_restored"]==r["cost_valid"]==r["model_initialized"]==str(int(mode!="bypass"))
                if mode!="bypass":
                    assert int(r["scratch_reuses"])==i and int(r["history_reuses"])==int(i==2)
                    assert int(r["cost_frame"])==i and np.isfinite(float(r["cost_ms"])) and float(r["cost_ms"])>0
            report["runs"][key]=rows;save()
    for i in range(3):
        frames={}
        for key in report["runs"]:
            path=out/f"{key}-{i}.f32";assert path.stat().st_size==ow*oh*16
            a=np.fromfile(path,dtype="<f4").reshape(oh,ow,4)
            assert np.isfinite(a).all() and np.any(a[...,:3]>0)
            frames[key]=a
        reference=frames["legacy-bypass"];active=frames["legacy-on"]
        assert np.any(np.abs(active[...,:3]-reference[...,:3])>1e-4),"model inactive"
        for variant in ("legacy","combined","mixed"):
            assert frames[variant+"-bypass"].tobytes()==reference.tobytes(),"original FSR state parity"
            assert frames[variant+"-off"].tobytes()==reference.tobytes(),"control state parity"
            assert frames[variant+"-on"].tobytes()==active.tobytes(),"active model state parity"
            report["comparisons"].append(dict(variant=variant,frame=i,bypass_exact=True,control_exact=True,active_exact=True))
        save()
    report["status"]="passed";save()
    print("V11_OWNER_READ_STATES_PASS",json.dumps(report,allow_nan=False),flush=True)
except Exception as e:
    report["status"]="failed";report["failure"]=str(e);save();raise
finally:
    for path in out.glob("*.f32"):path.unlink()
