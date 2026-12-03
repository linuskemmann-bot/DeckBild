"""One local evaluation entry point; no installer, capture hook or downloads.
Reuse the existing plan, capture validators, review, temporal metrics,
performance scope gate and alpha checklist. Missing inputs remain visible.
"""
import argparse,json,html,tempfile
from pathlib import Path
from comparison_campaign import plan,receipt,performance,require,canonical_hash,sha
from comparison_review import evaluate
def load(p):
    require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=4*1024*1024,"unsafe manifest")
    return json.loads(p.read_bytes())
def write(p,x):
    p.write_text(json.dumps(x,indent=2,allow_nan=False)+"\n",encoding="utf-8")
def index_result(root,summary):
    """Single local navigation page and integrity list, not authentication.
    Only fixed output links; no active content or external resources.
    """
    links={"visual":"visual/review.html","temporal":"temporal.json",
           "alpha":"alpha-readiness.json","game_visual":"game-visual/review.html",
           "game_performance":"game-performance.json"}
    h=["<!doctype html><meta charset=utf-8><title>DeckBild campaign</title>",
       "<style>body{font:16px system-ui;max-width:900px;margin:32px auto;padding:0 16px;background:#15191e;color:#eef}a{color:#8ed0ff}td,th{padding:10px;text-align:left;border-bottom:1px solid #444}small{color:#bbb}</style>",
       "<h1>DeckBild campaign</h1><p>Local results, not installation or release approval.</p>",
       "<h2>Stages</h2><table><tr><th>Stage</th><th>Status</th><th>Review</th></tr>"]
    for k,v in summary["stages"].items():
        link=links.get(k)
        cell=f'<a href="{link}">Open</a>' if link and (root/link).is_file() else ("<a href='summary.json'>Summary</a>" if k=="timing" else "—")
        h.append(f"<tr><td>{html.escape(k)}</td><td>{html.escape(v['status'])}</td><td>{cell}</td></tr>")
    h.append("</table><h2>References</h2><table><tr><th>Provider kind</th><th>Status</th><th>Completed cases</th></tr>")
    for k,v in summary["references"].items():
        h.append(f"<tr><td>{html.escape(k)}</td><td>{html.escape(v['status'])}</td><td>{v['completed_cases']}</td></tr>")
    h.append("</table><p>Imported provenance is declared, not independently verified. Synthetic results are not physical game measurements.</p><p><a href='summary.json'>Machine-readable summary</a> · <a href='integrity.json'>File digest list</a></p>")
    (root/"index.html").write_text("\n".join(h),encoding="utf-8")
    files={p.relative_to(root).as_posix():sha(p) for p in sorted(root.rglob("*")) if p.is_file()}
    write(root/"integrity.json",{"schema":"deckbild-result-integrity-v1","plan_sha256":summary["plan_sha256"],"files":files,"authenticated":False})
def run(workspace,out,external=(),authorized=False,dataset=None,timings=(),alpha=None,game_visual=None,authorized_visual=False,game_performance=None):
    workspace=Path(workspace);out=Path(out)
    require(not out.exists() and not out.is_symlink(),"output exists")
    p=plan(load(workspace/"plan.json"))
    roots=[workspace/k for k in ("identity","deckbild","conventional") if (workspace/k/"receipt.json").is_file()]
    require(len(roots)>=2 and roots[0].name=="identity" and roots[1].name=="deckbild","baseline and candidate required")
    require(not external or authorized is True,"explicit external comparison permission required")
    roots.extend(Path(x) for x in external)
    r=[receipt(p,load(x/"receipt.json")) for x in roots]
    require(r[0]["provider"]["kind"]=="identity" and r[1]["provider"]["kind"]=="deckbild","baseline and candidate kind")
    require(all(v["provider"]["kind"] in ("official_nvidia","community_port","unofficial_nvidia_client","synthetic_control","deckbild","conventional") for v in r[2:]),"unexpected provider")
    require(all(x["status"]=="complete" for x in r[0]["runs"]),"complete identity coverage required")
    require(p["lane"]!="game_capture","unaligned game capture requires separate qualitative review")
    # Bind report generation to exact declared provider receipts. Timings
    # refer to provider indices and existing scope-safe performance contract.
    measured=[]
    for i,j,ta,tb in timings:
        require(type(i) is int and type(j) is int and 0<=i<len(r) and 0<=j<len(r) and i!=j,"timing provider index")
        measured.append({"a":i,"b":j,"result":performance(p,r[i],r[j],load(Path(ta)),load(Path(tb)))})
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".comparison-",dir=out.parent) as temp:
        dest=Path(temp)/"result";dest.mkdir()
        report=evaluate(p,roots,r,dest/"visual")
        temporal=None
        if dataset is not None:
            from comparison_reference_adapter import temporal_review
            temporal=temporal_review(p,Path(dataset),workspace/"replay",roots,r)
            write(dest/"temporal.json",temporal)
        readiness=None
        if alpha is not None:
            from alpha_campaign_gate import assess
            a=Path(alpha)
            context=load(a/"lab-context.json") if (a/"lab-context.json").is_file() else None
            readiness=assess(load(a/"candidate.json"),load(a/"evidence.json"),context,a/"artifacts")
            write(dest/"alpha-readiness.json",readiness)
        game=None
        if game_visual is not None:
            require(alpha is not None,"alpha candidate required for visual capture")
            from alpha_visual_review import review as review_game
            g=Path(game_visual)
            game=review_game(load(g/"plan.json"),load(Path(alpha)/"candidate.json"),load(g/"receipt.json"),g/"captures",dest/"game-visual",authorized_visual)
        gp=None
        if game_performance is not None:
            require(alpha is not None,"alpha candidate required for gameplay comparison")
            from game_performance_review import from_local
            g=Path(game_performance)
            gp=from_local(load(g/"plan.json"),load(Path(alpha)/"candidate.json"),load(g/"receipt.json"),g/"reports")
            write(dest/"game-performance.json",gp)
        coverage=all(x["status"]=="complete" for v in r for x in v["runs"])
        stages={"visual":{"status":"complete" if coverage else "partial","report":"visual/report.json"},
            "temporal":{"status":"complete" if temporal else "not_run","report":"temporal.json" if temporal else None},
            "timing":{"status":"complete" if measured and all(t["result"]["comparable"] for t in measured) else "partial" if measured else "not_run","comparisons":measured},
            "alpha":{"status":"evaluated" if readiness else "not_run","report":"alpha-readiness.json" if readiness else None},
            "game_visual":{"status":game["status"] if game else "not_run","report":"game-visual/report.json" if game else None,"quantitative_metrics":False},
            "game_performance":{"status":gp["status"] if gp else "not_run","report":"game-performance.json" if gp else None}}
        references={}
        for kind in ("official_nvidia","community_port","unofficial_nvidia_client","synthetic_control"):
            relevant=[v for v in r if v["provider"]["kind"]==kind]
            n=sum(sum(x["status"]=="complete" for x in v["runs"]) for v in relevant)
            references[kind]={"status":"imported" if n else "unavailable","completed_cases":n,"provenance_independently_verified":False}
        summary={"schema":"deckbild-comparison-run-v1","plan_sha256":canonical_hash(p),"receipt_sha256":[canonical_hash(v) for v in r],"stages":stages,"references":references,"runtime_approved":False,"automatic_release":False,"external_provider_executed":False}
        write(dest/"summary.json",summary)
        index_result(dest,summary)
        # No overwrite of earlier campaign results. Same-directory staging
        # keeps a failed comparison from looking like a completed report.
        require(not out.exists() and not out.is_symlink(),"output exists")
        dest.rename(out)
    return summary
if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__);a.add_argument("workspace",type=Path);a.add_argument("out",type=Path)
    a.add_argument("--reference",type=Path,action="append",default=[]);a.add_argument("--authorized-reference",action="store_true")
    a.add_argument("--dataset",type=Path);a.add_argument("--alpha",type=Path)
    a.add_argument("--game-visual",type=Path);a.add_argument("--authorized-visual",action="store_true")
    a.add_argument("--game-performance",type=Path);a.add_argument("--lab-modules",type=Path)
    a.add_argument("--timing",nargs=4,action="append",default=[],metavar=("A","B","A_JSON","B_JSON"))
    x=a.parse_args()
    if x.game_performance is not None:
        import sys
        require(x.lab_modules is not None and x.lab_modules.is_dir(),"trusted Lab modules required")
        sys.path.insert(0,str(x.lab_modules.resolve()))
    print(json.dumps(run(x.workspace,x.out,x.reference,x.authorized_reference,x.dataset,[(int(i),int(j),a,b) for i,j,a,b in x.timing],x.alpha,x.game_visual,x.authorized_visual,x.game_performance),indent=2,allow_nan=False))
