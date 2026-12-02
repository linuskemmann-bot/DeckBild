#!/usr/bin/env python3
"""Read-only, standalone Vulkan CNN benchmark. No game, plugin or network access."""
import argparse,array,hashlib,json,math,os,re,statistics,subprocess,sys,tempfile
from pathlib import Path

W,H=1280,800
N=W*H
MODEL="02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"
FILES=("cnn","cnn.spv","input.f32","weights.f32","reference.f32","deck_hardware_bench.py")

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()

def floats(path,count):
    v=array.array("f")
    if v.itemsize!=4 or path.stat().st_size!=count*4:raise ValueError(f"Bad float32 data: {path}")
    with path.open("rb") as f:v.fromfile(f,count)
    if sys.byteorder!="little":v.byteswap()
    return v

def verify_output(on,off,source,valid,reference):
    if off.tobytes()!=source.tobytes():raise ValueError("Off must preserve input exactly")
    worst=0.;protected=0;changed=0
    for p in range(N):
        i=p*3
        mask=not valid[p] or max(source[i:i+3])>=.98 or max(source[i:i+3])<=.005
        if mask:
            protected+=1
            if on[i:i+3]!=source[i:i+3]:raise ValueError(f"Guard failed at pixel {p}")
        elif on[i:i+3]!=source[i:i+3]:changed+=1
        for c in range(i,i+3):
            if not math.isfinite(on[c]):raise ValueError("Nonfinite output")
            worst=max(worst,abs(on[c]-reference[c]))
    if worst>2e-5 or not changed or not protected:raise ValueError(f"Parity failure: {worst}")
    return {"max_reference_error":worst,"protected_pixels":protected,"changed_pixels":changed,"off_exact":True}

def device(log,physical):
    d=re.search(r"^device=(.+) type=(\d+)\s*$",log,re.M)
    v=re.search(r"^device_identity=(\d+):(\d+):(\d+):(\d+)\s*$",log,re.M)
    if not d or not v:raise ValueError("No verifiable Vulkan device identity")
    vendor,dev,driver,api=map(int,v.groups())
    typ=int(d[2])
    if physical and (vendor!=0x1002 or typ not in (1,2)):raise ValueError("Physical AMD device required")
    if not physical and typ!=4:raise ValueError("Software check requires CPU Vulkan")
    return {"name":d[1],"type":typ,"vendor_id":vendor,"device_id":dev,"driver_version":driver,"api_version":api}

def main():
    a=argparse.ArgumentParser()
    a.add_argument("--out",type=Path,required=True,help="New JSON report path; never overwrites")
    a.add_argument("--software-check",action="store_true",help="CI only; never qualifies physical hardware")
    p=a.parse_args()
    root=Path(__file__).resolve().parent
    if p.out.exists():raise FileExistsError(p.out)
    manifest=json.loads((root/"manifest.json").read_text())
    if manifest["model_sha256"]!=MODEL or manifest["resolution"]!=[W,H] or set(manifest["files"])!=set(FILES):raise ValueError("Wrong manifest")
    for name in FILES:
        if sha(root/name)!=manifest["files"][name]:raise ValueError(f"Hash mismatch: {name}")
    x=floats(root/"input.f32",N*14)
    source=x[N*11:];valid=bytearray(x[i*11+10]==1.0 for i in range(N))
    del x
    reference=floats(root/"reference.f32",N*3)
    env=os.environ.copy()
    for key in ("DECKBILD_DOT4_INFER","DECKBILD_REQUIRE_AMD_GPU","DECKBILD_CNN_TIMING"):env.pop(key,None)
    if not p.software_check:env["DECKBILD_REQUIRE_AMD_GPU"]="1"
    env["DECKBILD_CNN_TIMING"]="1"
    rows={str(m):[] for m in (1,2,3,4)};identity=None
    orders=((1,4,2,3),(3,2,4,1)) if not p.software_check else ((1,4),)
    with tempfile.TemporaryDirectory(prefix="deckbild-bench-") as tmp:
        for cycle,order in enumerate(orders):
            for m in order:
                prefix=Path(tmp)/f"case-{cycle}-{m}"
                cmd=[str(root/"cnn"),str(root/"cnn.spv"),str(root/"input.f32"),str(root/"weights.f32"),str(prefix),str(W),str(H),"11","16","2","2","1","4",str(m)]
                r=subprocess.run(cmd,env=env,check=True,timeout=240,capture_output=True,text=True)
                log=r.stdout+"\n"+r.stderr
                if re.search(r"validation error|VUID-|UNASSIGNED-",log,re.I):raise ValueError("Vulkan validation failure")
                dev=device(log,not p.software_check)
                if identity is None:identity=dev
                if dev!=identity:raise ValueError("Vulkan device changed during comparison")
                times=[float(v) for v in re.findall(r"^cnn_timing_ms=([0-9.eE+-]+)\s*$",log,re.M)]
                if len(times)!=20 or any(not math.isfinite(t) or t<=0 for t in times):raise ValueError("Invalid timings")
                actual=floats(Path(str(prefix)+"-on.f32"),N*3)
                off=floats(Path(str(prefix)+"-off.f32"),N*3)
                proof=verify_output(actual,off,source,valid,reference)
                rows[str(m)].append({"cycle":cycle,"samples_ms":times,"parity":proof})
                print(f"Mode {m}, median {statistics.median(times):.3f} ms, parity passed",flush=True)
    stats={}
    for m,cycles in rows.items():
        times=sorted(t for c in cycles for t in c["samples_ms"])
        if times:stats[m]={"median_ms":statistics.median(times),"p95_ms":times[math.ceil(.95*len(times))-1],"count":len(times),"cycles":cycles}
    report={"runtime_approved":False,"physical_amd_test":not p.software_check,"steam_deck_identity_unverified":True,
            "device":identity,"resolution":[W,H],"source_commit":manifest["source_commit"],"model_sha256":MODEL,
            "isolated_cnn_only":True,"timing_budget_ms":2.0,"modes":stats,
            "isolated_mode4_p95_within_budget":stats["4"]["p95_ms"]<=2.0}
    with p.out.open("x") as f:json.dump(report,f,indent=2);f.write("\n")
    print("Report saved:",p.out)
if __name__=="__main__":main()
