"""Verify isolated native DLL model execution, GPU retirement and fallback."""
from pathlib import Path
import hashlib,json,math,re,sys
import numpy as np
root=Path(sys.argv[1])
report={"schema":"native-alpha-review-v1","fixture_only":True,"runtime_approved":False,"physical_game_approved":False,"modes":{},"status":"pending"}
try:
    for mode in ("bypass","limit"):
        p=root/mode
        text=(p/"stdout.log").read_text(errors="replace")
        rows=[]
        for line in re.findall(r"^NATIVE_ALPHA_FRAME (.*)$",text,re.M):
            pairs=[x.split("=",1) for x in line.split()]
            row=dict(pairs)
            assert len(row)==len(pairs),"duplicate receipt keys"
            rows.append(row)
        assert len(rows)==3 and [int(r["frame"]) for r in rows]==[0,1,2],(mode,rows)
        expect=["1","0","0"] if mode=="limit" else ["0","0","0"]
        assert [r["recorded"] for r in rows]==expect and [r["restored"] for r in rows]==expect
        assert all(r["fixture_only"]=="1" and r["runtime_approved"]=="0" and r["retired"]=="1" for r in rows)
        assert [r["cost_valid"] for r in rows]==expect
        assert all(r["mode"]==mode for r in rows)
        assert [r["route"] for r in rows]==(["3","2","2"] if mode=="limit" else ["1","1","1"]),"unexpected bypass cause"
        assert all(math.isfinite(float(r["cost_ms"])) for r in rows)
        if mode=="limit":
            assert int(rows[0]["cost_frame"])==0 and float(rows[0]["cost_ms"])>2
        assert all(float(r["cost_ms"])==0 for r in rows if r["cost_valid"]=="0")
        report["modes"][mode]=rows
        assert "ALPHA_SEQUENCE_PASS" in text
    frames={}
    for mode in ("bypass","limit"):
        frames[mode]=[]
        for i in range(3):
            p=root/mode/f"out-{i}.f32"
            assert p.stat().st_size==1280*800*16
            a=np.fromfile(p,dtype="<f4").reshape(800,1280,4)
            assert np.isfinite(a).all() and np.any(a[...,:3]>0)
            frames[mode].append(a)
    d=np.abs(frames["limit"][0][...,:3]-frames["bypass"][0][...,:3])
    count=int(np.any(d>1e-4,axis=-1).sum())
    assert count>0,"native probe did not change actual FSR output"
    report["probe_changed_pixels"]=count;report["probe_mean_delta"]=float(d.mean())
    report["probe_max_delta"]=float(d.max());report["status"]="passed"
    # FSR has temporal history after the probe; no false bit-exact claim
    # for subsequent bypass frames.
    report["last_reset_bit_exact"]=frames["limit"][2].tobytes()==frames["bypass"][2].tobytes()
    print("NATIVE_ALPHA_REVIEW_PASS",json.dumps(report),flush=True)
finally:
    (root/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    for p in root.glob("*/*.f32"):p.unlink()
