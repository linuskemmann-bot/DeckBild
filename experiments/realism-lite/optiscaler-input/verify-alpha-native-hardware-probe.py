"""Offline, stdlib-only verifier of the controlled renderer on a candidate AMD GPU.

Not a game test, device identity attestation or performance approval.
Never uploads raw frames. No invented load sample, no minimum 2 ms cost.
Use python3 (without -O). Leave source evidence untouched on failure.
"""
import argparse
from array import array
import hashlib
import json
import math
from pathlib import Path
import re
import sys

W,H=1280,800
MODES=("bypass","probe")
KEYS=set("mode frame recorded restored route load_known gpu_percent cost_valid cost_frame cost_ms retired fixture_only runtime_approved".split())
def require(ok,why):
    if not ok:
        raise ValueError(why)
def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()
def receipts(path,mode):
    text=path.read_text(encoding="utf-8",errors="strict")
    rows=[]
    for line in text.splitlines():
        if line.startswith("NATIVE_ALPHA_FRAME "):
            pairs=[part.split("=",1) for part in line.split()[1:]]
            row=dict(pairs)
            require(len(pairs)==len(row) and set(row)==KEYS,"receipt schema")
            rows.append(row)
    require(len(rows)==3,"exactly three frames")
    require(text.count("NATIVE_REVIEW_BACKEND_OPEN_PASS version=3.1.6")==1,"actual FSR backend Open")
    require(text.count(f"ALPHA_SEQUENCE_PASS mode={mode} frames=3 fixture_only=1 runtime_approved=0")==1,"sequence complete")
    adapters=re.findall(r"^NATIVE_REVIEW_ADAPTER vendor=(\d+) device=(\d+) software_flag=([01])$",text,re.M)
    require(len(adapters)==1,"one adapter receipt")
    adapter=dict(zip(("vendor","device","software_flag"),map(int,adapters[0])))
    # Candidate only: vendor/device identifiers do not prove physical execution.
    require(adapter["vendor"]==0x1002 and adapter["device"]>0 and adapter["software_flag"]==0,"not a candidate AMD hardware adapter")
    for i,r in enumerate(rows):
        active=mode=="probe" and i==0
        expected={"mode":mode,"frame":str(i),"recorded":str(int(active)),"restored":str(int(active)),
                  "route":str(3 if active else 1 if mode=="bypass" else 2),"load_known":"0","cost_valid":str(int(active)),
                  "cost_frame":"0","retired":"1","fixture_only":"1","runtime_approved":"0"}
        require(all(r[k]==v for k,v in expected.items()),f"{mode} frame {i}: route, ownership or telemetry receipt")
        require(float(r["gpu_percent"])==0,"unknown load must not be used")
        cost=float(r["cost_ms"])
        require(math.isfinite(cost) and (cost>0 if active else cost==0),"invalid cost")
    return adapter,rows
def read_frame(path):
    require(path.stat().st_size==W*H*16,"invalid frame length")
    a=array("f")
    require(a.itemsize==4,"unsupported float representation")
    with path.open("rb") as f:
        a.fromfile(f,W*H*4)
    if sys.byteorder!="little":
        a.byteswap()
    require(all(math.isfinite(x) for x in a),"nonfinite frame")
    require(any(a[i]>0 for i in range(len(a)) if i%4!=3),"empty RGB frame")
    return a
def verify(root):
    report={"schema":"native-alpha-hardware-probe-v1","fixture_only":True,"runtime_approved":False,
            "physical_game_approved":False,"physical_hardware_attested":False,"status":"pending"}
    for mode in MODES:
        adapter,rows=receipts(root/mode/"stdout.log",mode)
        report.setdefault("adapters",{})[mode]=adapter
        report.setdefault("modes",{})[mode]=rows
        report.setdefault("log_sha256",{})[mode]=digest(root/mode/"stdout.log")
    require(report["adapters"]["bypass"]==report["adapters"]["probe"],"adapter mismatch")
    count=0;total=0.;maximum=0.
    for i in range(3):
        p=root/"bypass"/f"out-{i}.f32";q=root/"probe"/f"out-{i}.f32"
        a,b=read_frame(p),read_frame(q)
        report.setdefault("frame_sha256",{})[str(i)]={"bypass":digest(p),"probe":digest(q)}
        if i==0:
            for j in range(0,len(a),4):
                x,y,z=(abs(a[j+k]-b[j+k]) for k in range(3))
                count+=max(x,y,z)>1e-4
                total+=x+y+z
                maximum=max(maximum,x,y,z)
        if i==2:
            require(report["frame_sha256"]["2"]["bypass"]==report["frame_sha256"]["2"]["probe"],"reset frame not bit exact")
    require(count>0,"probe did not change RGB output")
    cost=float(report["modes"]["probe"][0]["cost_ms"])
    report.update(status="passed",candidate_adapter_only=True,model_ms=cost,within_2ms=cost<=2,
                  changed_pixels=count,mean_rgb_delta=total/(W*H*3),max_rgb_delta=maximum,last_reset_bit_exact=True)
    return report
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    args=parser.parse_args()
    require(sys.flags.optimize==0,"do not run optimized")
    result=args.root/"hardware-probe-report.json"
    try:
        report=verify(args.root)
    except Exception as e:
        report={"schema":"native-alpha-hardware-probe-v1","status":"failed","error":str(e),
                "fixture_only":True,"runtime_approved":False,"physical_game_approved":False,"physical_hardware_attested":False}
        result.write_text(json.dumps(report,indent=2)+"\n")
        raise
    result.write_text(json.dumps(report,indent=2)+"\n")
    print("NATIVE_ALPHA_HARDWARE_PROBE_PASS",json.dumps(report))
if __name__=="__main__":
    main()
