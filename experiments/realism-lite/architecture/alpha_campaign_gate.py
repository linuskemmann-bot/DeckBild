"""Alpha campaign decision gates. No installation, execution or promotion.

A manifest binds exact package/model/shader identities, not a future route
chosen from guessed capabilities. Evidence receipts must refer to that frozen
manifest. Device-trial eligibility is distinct from release approval.
"""
import argparse,json,re
from pathlib import Path
from comparison_campaign import require,fields,canonical_hash,digest,extent,token,sha
SCHEMA="deckbild-alpha-candidate-v1"
ROUTES={"native_scene","ffx_scene","other_scene","presentation_color"}
BUILD_GATES=("shader_parity","exact_bypass","lifecycle","package_rollback")
COMMON_ROUTE=("actual_route","queue_owner","resource_state","lifetime","color_encoding","native_frame_order")
SCENE_ROUTE=("pre_ui","aligned_geometry","motion_convention")
def manifest(m):
    require(fields(m,"schema candidate revision model_sha256 package_sha256 shader_sha256 route extent default_off fg_mode stable_package_sha256"),"candidate fields")
    require(m["schema"]==SCHEMA and token(m["candidate"]) and isinstance(m["revision"],str) and re.fullmatch(r"[a-f0-9]{40}",m["revision"]),"candidate identity")
    require(all(digest(m[k]) for k in ("model_sha256","package_sha256","stable_package_sha256")) and m["package_sha256"]!=m["stable_package_sha256"],"package/model identity")
    s=m["shader_sha256"]
    require(type(s) is dict and 1<=len(s)<=32 and all(token(k) and digest(v) for k,v in s.items()),"shader identity")
    require(m["route"] in ROUTES and extent(m["extent"]) and m["default_off"] is True and m["fg_mode"]=="off","alpha scope")
    return m
def evidence(m,e,lab=None):
    require(fields(e,"candidate_sha256 gate status scope lab_sha256 artifact_sha256"),"evidence fields")
    require(e["candidate_sha256"]==canonical_hash(m) and digest(e["artifact_sha256"]),"foreign candidate evidence")
    gates=set(BUILD_GATES+COMMON_ROUTE+SCENE_ROUTE+("hud_scope_accepted","owner_authorization","rollback_preflight"))
    require(e["gate"] in gates and e["status"] in ("passed","failed","unknown"),"gate status")
    if e["gate"] in BUILD_GATES:
        require(e["scope"]=="isolated_candidate" and e["lab_sha256"] is None,"build evidence scope")
    else:
        require(lab is not None and e["scope"]=="physical_device_preflight" and e["lab_sha256"]==lab["report_sha256"],"physical evidence scope")
    return e
def assess(m,records,lab=None,artifact_dir=None):
    manifest(m)
    if lab is not None:
        require(lab.get("schema")=="deckbild-lab-context-v1" and digest(lab.get("report_sha256")) and lab.get("runtime_approved") is False,"Lab context")
    seen={}
    require(type(records) is list and len(records)<=32,"evidence count")
    for e in records:
        evidence(m,e,lab);require(e["gate"] not in seen,"duplicate gate")
        if artifact_dir is not None:
            require(sha(artifact_dir/(e["gate"]+".json"))==e["artifact_sha256"],"evidence artifact digest mismatch")
        seen[e["gate"]]=e["status"]
    def missing(gates):return [k for k in gates if seen.get(k)!="passed"]
    build=missing(BUILD_GATES)
    route_gates=COMMON_ROUTE+(("hud_scope_accepted",) if m["route"]=="presentation_color" else SCENE_ROUTE)
    device=missing(route_gates+("owner_authorization","rollback_preflight"))
    if lab is None:device.insert(0,"lab_context_missing")
    elif lab.get("stages",{}).get("environment",{}).get("status")!="passed":device.insert(0,"lab_environment_not_passed")
    # Lab stage results provide context, not approval for the runtime; a
    # blocked benchmark does not erase usable metadata. Actual game quality,
    # physical model performance and safe restore are later acceptance tests.
    return {"schema":"deckbild-alpha-readiness-v1","candidate_sha256":canonical_hash(m),
            "candidate":m["candidate"],"route":m["route"],"extent":m["extent"],
            "build_review_ready":not build and artifact_dir is not None,"build_missing":build,
            "device_trial_checklist_complete":not build and not device and artifact_dir is not None,"device_missing":device,
            "evidence_operator_declared":True,"artifact_contents_hash_verified":artifact_dir is not None,"physical_acceptance_required":True,
            "installation_authorized_by_tool":False,"runtime_approved":False,"automatic_release":False}
def check_packages(m,candidate,stable):
    manifest(m)
    require(sha(candidate)==m["package_sha256"] and sha(stable)==m["stable_package_sha256"],"package identity mismatch")
    return {"candidate_sha256":canonical_hash(m),"candidate_package_verified":True,"stable_package_verified":True,"rollback_executed":False}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("manifest",type=Path);p.add_argument("evidence",type=Path);p.add_argument("out",type=Path);p.add_argument("--lab-context",type=Path);p.add_argument("--artifact-dir",required=True,type=Path)
    a=p.parse_args()
    load=lambda x:json.loads(x.read_text())
    d=assess(load(a.manifest),load(a.evidence),load(a.lab_context) if a.lab_context else None,a.artifact_dir)
    with a.out.open("x",encoding="utf-8") as f:json.dump(d,f,indent=2,allow_nan=False)
