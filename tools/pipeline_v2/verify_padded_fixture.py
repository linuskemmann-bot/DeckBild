"""Actual signed FSR3.1.6 on WARP, full output and inactive region checks."""
import hashlib,json,re,subprocess,sys
from pathlib import Path
import numpy as np
exe,loader,out=map(lambda x:Path(x).resolve(),sys.argv[1:])
out.mkdir(exist_ok=False)
r={"schema":"deckbild-padded-owner-fixture-v1","fixture_only":True,"runtime_approved":False,"physical_game_approved":False,"logical":[853,533],"allocation":[936,584],"output":[1280,800],"status":"pending","runs":{},"comparisons":[],"fixture_sha256":hashlib.sha256(exe.read_bytes()).hexdigest(),"padding_checks":{}}
def save():(out/"report.json").write_text(json.dumps(r,sort_keys=True,indent=2,allow_nan=False)+"\n")
save()
try:
    for mode in ("bypass","off","on"):
        p=subprocess.run([str(exe),str(loader),str(out/mode),"853","533","1280","800",mode,"padded"],capture_output=True,text=True,timeout=600)
        print(p.stdout,flush=True);print(p.stderr,flush=True)
        assert p.returncode==0
        assert f"ALPHA_SEQUENCE_PASS mode={mode} frames=3 fixture_only=1 runtime_approved=0" in p.stdout
        rows=[dict(x.split("=",1) for x in l.split()) for l in re.findall(r"^ALPHA_FRAME (.*)$",p.stdout,re.M)]
        assert len(rows)==3 and all(x["provider_calls"]==x["retired"]=="1" and x["model_recorded"]==x["alpha_restored"]==str(int(mode!="bypass")) for x in rows)
        pads=re.findall(r"^PADDED_REGION_PASS frame=(\d+) pixels=(\d+)$",p.stdout,re.M)
        assert pads==([] if mode=="bypass" else [(str(i),str(936*584-853*533)) for i in range(3)])
        r["runs"][mode]=rows;r["padding_checks"][mode]=[int(n) for _,n in pads];save()
    for i in range(3):
        frames={}
        for k in r["runs"]:
            path=out/f"{k}-{i}.f32";assert path.stat().st_size==1280*800*16
            a=np.fromfile(path,dtype="<f4");assert np.isfinite(a).all() and np.any(a>0);frames[k]=a
        assert frames["bypass"].tobytes()==frames["off"].tobytes(),"control parity"
        assert np.any(np.abs(frames["on"]-frames["bypass"])>1e-4),"active model"
        r["comparisons"].append({"frame":i,"control_bit_exact":True,"active_changed":True,"bypass_sha256":hashlib.sha256(frames["bypass"].tobytes()).hexdigest(),"active_sha256":hashlib.sha256(frames["on"].tobytes()).hexdigest()})
    r["status"]="passed";save();print("V2_PADDED_OWNER_FIXTURE_PASS 9 frames 3 control pairs 6 padding checks",flush=True)
except Exception as e:
    r["status"]="failed";r["failure"]=str(e);save();raise
finally:
    for p in out.glob("*.f32"):p.unlink()
