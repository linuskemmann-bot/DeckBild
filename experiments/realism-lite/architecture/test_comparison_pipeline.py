"""End-to-end integration on actual frozen model and original corpus.
Only synthetic reference control; not official NVIDIA output or hardware."""
import argparse,json,copy,tempfile
from pathlib import Path
from comparison_replay_adapter import run as generate
from comparison_reference_adapter import import_legacy,legacy
from comparison_run import run,load,write
from comparison_campaign import canonical_hash,sha
def expect_reject(fn):
    try:fn()
    except (ValueError,AssertionError):return
    raise AssertionError("invalid input accepted")
def exercise(dataset,weights,out):
    out.mkdir(parents=True,exist_ok=False)
    workspace=out/"workspace";generate(dataset,weights,workspace,render_review=False)
    assert not (workspace/"review").exists()
    p=load(workspace/"plan.json")
    ext=out/"synthetic-legacy";legacy.control(dataset,workspace/"replay",ext)
    expect_reject(lambda:import_legacy(p,dataset,workspace/"replay",ext,out/"unauthorized",["color"]))
    converted=out/"synthetic-converted"
    r=import_legacy(p,dataset,workspace/"replay",ext,converted,["color"],True)
    assert r["provider"]["kind"]=="synthetic_control"
    v=run(workspace,out/"combined",[converted],True,dataset)
    assert v["stages"]["visual"]["status"]==v["stages"]["temporal"]["status"]=="complete"
    assert v["stages"]["timing"]["status"]==v["stages"]["alpha"]["status"]=="not_run"
    assert v["references"]["official_nvidia"]["status"]==v["references"]["community_port"]["status"]=="unavailable"
    assert v["references"]["synthetic_control"]["completed_cases"]==len(p["cases"])
    assert v["external_provider_executed"] is v["runtime_approved"] is False
    result=out/"combined"
    inventory=load(result/"integrity.json")
    assert inventory["authenticated"] is False
    assert inventory["plan_sha256"]==canonical_hash(p)
    assert set(inventory["files"])=={f.relative_to(result).as_posix() for f in result.rglob("*") if f.is_file() and f.name!="integrity.json"}
    assert all(sha(result/name)==digest for name,digest in inventory["files"].items())
    assert "visual/review.html" in (result/"index.html").read_text()
    assert "official_nvidia" in (result/"index.html").read_text()
    # Retain the former non-vacuity and target-relative MAE checks in the
    # actual integrated review rather than rendering a second report.
    visual=load(result/"visual"/"report.json")
    errors=[]
    for c in visual["rows"]:
        for frame in c["frames"]:
            rows=frame["metrics"]
            candidate=next(r for r in rows if r["provider_index"]==1 and "vs_references" in r)
            ref=next(r for r in candidate["vs_references"] if r["kind"]=="conventional")
            base=next(r for r in rows if r["provider_index"]==2 and "vs_identity" in r)
            errors.append((base["vs_identity"]["rgb_mae"],ref["metrics"]["rgb_mae"]))
    assert len(errors)==sum(c["frames"] for c in p["cases"]) and sum(x for x,y in errors)>0
    import numpy as np
    # Pinned previous successful run 47087884342, same inputs and model.
    assert abs(float(np.mean([x for x,y in errors]))-.02214055222978257)<1e-10
    assert abs(float(np.mean([y for x,y in errors]))-.02170069583502525)<1e-10
    temporal=load(result/"temporal.json")
    assert len(temporal["rows"])==len(p["cases"])
    for row in temporal["rows"]:
        a={x["kind"]:x["metrics"] for x in row["providers"]}
        assert row["verified_history_pixels"]>0
        assert a["identity"]==a["synthetic_control"]
        assert a["conventional"]["mae"]==a["conventional"]["temporal_residual_mae"]==0
        assert a["deckbild"]["temporal_residual_mae"] is not None
        assert a["deckbild"]["materials"]
    expect_reject(lambda:run(workspace,out/"combined",[converted],True,dataset))
    expect_reject(lambda:run(workspace,out/"unauthorized-run",[converted],False,dataset))
    modified=copy.deepcopy(p);modified["cases"][0]["settings_sha256"]="0"*64
    expect_reject(lambda:import_legacy(modified,dataset,workspace/"replay",ext,out/"bad",["color"],True))
    # Preserve missing reference status; do not treat unavailable as zero.
    partial=copy.deepcopy(r);partial["runs"][0].update(output_sha256=None,aligned=False,status="unsupported")
    write(converted/"receipt.json",partial)
    q=run(workspace,out/"partial",[converted],True,dataset)
    assert q["stages"]["visual"]["status"]=="partial"
    assert q["references"]["synthetic_control"]["completed_cases"]==len(p["cases"])-1
    write(converted/"receipt.json",r)
    # Tampered captured bytes must not publish a completed result.
    f=converted/(p["cases"][0]["id"]+".npy")
    with f.open("ab") as h:h.write(b"changed")
    expect_reject(lambda:run(workspace,out/"tampered",[converted],True,dataset))
    assert not (out/"tampered").exists()
    print("campaign_complete="+json.dumps({"cases":len(p["cases"]),"frames":sum(c["frames"] for c in p["cases"]),"providers":4,"temporal_metrics":True,"material_metrics":True,"reference_import":"synthetic_control","official_nvidia_available":False,"physical_performance_measured":False,"runtime_approved":False,"checks":8}),flush=True)
if __name__=="__main__":
    a=argparse.ArgumentParser()
    for n in ("dataset","weights","out"):a.add_argument(n,type=Path)
    x=a.parse_args();exercise(x.dataset,x.weights,x.out)
