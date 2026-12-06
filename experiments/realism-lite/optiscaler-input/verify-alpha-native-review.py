"""Verify isolated native DLL model execution, GPU retirement and fallback."""
from pathlib import Path
import hashlib,json,math,re,sys
import numpy as np
root=Path(sys.argv[1])
report={"schema":"native-alpha-review-v2","fixture_only":True,"runtime_approved":False,"physical_game_approved":False,"modes":{},"status":"pending"}
try:
    for mode in ("bypass","limit","probe"):
        p=root/mode
        text=(p/"stdout.log").read_text(errors="replace")
        rows=[]
        for line in re.findall(r"^NATIVE_ALPHA_FRAME (.*)$",text,re.M):
            pairs=[x.split("=",1) for x in line.split()]
            row=dict(pairs)
            assert len(row)==len(pairs),"duplicate receipt keys"
            rows.append(row)
        assert len(rows)==3 and [int(r["frame"]) for r in rows]==[0,1,2],(mode,rows)
        expect=["1","0","0"] if mode!="bypass" else ["0","0","0"]
        assert [r["recorded"] for r in rows]==expect and [r["restored"] for r in rows]==expect
        assert all(r["fixture_only"]=="1" and r["runtime_approved"]=="0" and r["retired"]=="1" for r in rows)
        assert [r["cost_valid"] for r in rows]==expect
        assert all(r["mode"]==mode for r in rows)
        assert [r["route"] for r in rows]==(["3","2","2"] if mode!="bypass" else ["1","1","1"]),"unexpected bypass cause"
        assert all(math.isfinite(float(r["cost_ms"])) for r in rows)
        if mode!="bypass":
            assert int(rows[0]["cost_frame"])==0 and float(rows[0]["cost_ms"])>(2 if mode=="limit" else 0)
        assert [r["load_known"] for r in rows]==(["0","1","1"] if mode=="limit" else ["0","0","0"])
        assert [float(r["gpu_percent"]) for r in rows]==([0,75,75] if mode=="limit" else [0,0,0])
        assert text.count("NATIVE_REVIEW_BACKEND_OPEN_PASS version=3.1.6")==1
        adapters=re.findall(r"^NATIVE_REVIEW_ADAPTER vendor=(\d+) device=(\d+) software_flag=([01])$",text,re.M)
        assert len(adapters)==1,"missing or duplicate adapter receipt"
        report.setdefault("adapters",{})[mode]=dict(zip(("vendor","device","software_flag"),map(int,adapters[0])))
        assert all(float(r["cost_ms"])==0 for r in rows if r["cost_valid"]=="0")
        report["modes"][mode]=rows
        assert "ALPHA_SEQUENCE_PASS" in text
    frames={}
    for mode in ("bypass","limit","probe"):
        frames[mode]=[]
        for i in range(3):
            p=root/mode/f"out-{i}.f32"
            assert p.stat().st_size==1280*800*16
            a=np.fromfile(p,dtype="<f4").reshape(800,1280,4)
            assert np.isfinite(a).all() and np.any(a[...,:3]>0)
            frames[mode].append(a)
    assert report["adapters"]["bypass"]==report["adapters"]["limit"]==report["adapters"]["probe"],"adapter mismatch"
    for mode in ("limit","probe"):
        d=np.abs(frames[mode][0][...,:3]-frames["bypass"][0][...,:3])
        count=int(np.any(d>1e-4,axis=-1).sum())
        assert count>0,"native probe did not change actual FSR output"
        exact=frames[mode][2].tobytes()==frames["bypass"][2].tobytes()
        report.setdefault("comparisons",{})[mode]={"changed_pixels":count,"mean_delta":float(d.mean()),"max_delta":float(d.max()),"last_reset_bit_exact":exact}
        # Only the explicit reset frame is required to match the controlled baseline.
        assert exact,"reset frame differed from baseline"
    report["status"]="passed"
    print("NATIVE_ALPHA_REVIEW_PASS",json.dumps(report),flush=True)
finally:
    (root/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    for p in root.glob("*/*.f32"):p.unlink()
