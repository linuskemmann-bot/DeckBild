"""Read-only adapter for Lab's existing canonical report contract.

Use the actual fixed_report/analyze_measurement modules from a trusted local
Lab checkout or extracted released package. Never ship private report bytes
in public artifacts; no new collector, hardware benchmark or upload.
"""
import argparse,json,hashlib,sys
from pathlib import Path
from comparison_campaign import require,canonical_hash,digest
LIMIT=4*1024*1024
def load_report(path,expected_sha256,encode,analyze):
    require(digest(expected_sha256),"expected Lab outbox digest required")
    require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=LIMIT,"report file")
    with path.open("rb") as f:raw=f.read(LIMIT+1)
    require(len(raw)<=LIMIT and hashlib.sha256(raw).hexdigest()==expected_sha256,"Lab digest mismatch")
    r=json.loads(raw)
    require(encode(r)==raw,"not exact canonical Lab envelope")
    a=analyze(r)
    require(a["gpu_execution_verified"] is False,"unexpected evidence contract")
    s=r["stages"];e=s["environment"]["data"] or {};g=s["gameplay"]["data"] or {}
    # Do not turn blocked hardware stages into failures or infer execution
    # permission from an import table, a static inventory, a descriptor or FPS.
    return {"schema":"deckbild-lab-context-v1","report_sha256":expected_sha256,
            "run_id":r["run_id"],"lab_version":e.get("lab_version"),
            "requested_profile":e.get("requested_profile"),
            "stages":{k:{"status":v["status"],"reason":v["reason"]} for k,v in s.items()},
            "observer_preflight":e.get("observer_preflight"),
            "native_evidence_status":g.get("native_evidence_status","not_reported"),
            "analysis":a,"independent_route_verified":False,
            "physical_game_model_verified":False,"runtime_approved":False}
def context_from_file(path,expected_sha256):
    from fixed_report import encode
    from analyze_measurement import analyze
    return load_report(path,expected_sha256,encode,analyze)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("report",type=Path);p.add_argument("sha256");p.add_argument("out",type=Path)
    p.add_argument("--lab-modules",required=True,type=Path,help="trusted local released Lab modules")
    a=p.parse_args()
    require(a.lab_modules.is_dir(),"Lab module directory")
    sys.path.insert(0,str(a.lab_modules.resolve()))
    c=context_from_file(a.report,a.sha256)
    with a.out.open("x",encoding="utf-8") as f:json.dump(c,f,indent=2,allow_nan=False)
