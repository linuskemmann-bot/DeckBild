"""Connect the existing replay contract and frozen 1107-parameter model to
the new comparison campaign. Evaluation only; no retraining, game changes,
external DLL or upload. Outputs are local synthetic replay captures.
"""
import argparse,json,sys
from pathlib import Path
import numpy as np
import torch
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"teacher"))
from reference_replay import replay,feat
from sequence_dataset import validate
from residual_context_train import restore
from robust_temporal import Guard
from comparison_campaign import SCHEMA,canonical_hash,sha,plan,receipt
from comparison_review import evaluate
HASH="02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"

def run(dataset,weights,out,*,render_review=True):
    torch.set_num_threads(2)
    assert sha(weights)==HASH
    model=Guard(restore(weights,(1,4)),.1,False)
    manifest=validate(dataset)
    out.mkdir(parents=True,exist_ok=False)
    packet=out/"replay"
    replay_manifest=replay(dataset,packet)
    p={"schema":SCHEMA,"lane":"temporal_proxy_fp32","stage":"pre_ui","cases":[]}
    cases=[]
    for c,r in zip(manifest["clips"],replay_manifest["clips"]):
        if c["split"]!="test":continue
        with np.load(dataset/c["file"],allow_pickle=False) as z:
            t,h,w,ch=z["input"].shape
        assert ch==3 and t>=2
        # The input hash binds the target-free replay; the settings hash
        # binds identical capture geometry/encoding and reset semantics.
        settings={"encoding":replay_manifest["encoding"],"motion":replay_manifest["motion"],"depth":replay_manifest["depth"],"stage":replay_manifest["stage"],"extent":[w,h],"reset":[0],"fg":"off"}
        p["cases"].append({"id":c["clip_id"],"family":c["family"],"split":"holdout","input_sha256":r["sha256"],"render_extent":[w,h],"output_extent":[w,h],"frames":t,"reset_indices":[0],"warmup_frames":0,"settings_sha256":canonical_hash(settings)})
        cases.append(c)
    plan(p)
    (out/"plan.json").write_text(json.dumps(p,indent=2)+"\n")
    model_bin=sha(HERE.parent/"teacher"/"residual_context_train.py")
    specs=[
        ("identity","Original source",sha(Path(__file__)),None,"exact input copy",["color"]),
        ("deckbild","DeckBild frozen blend-0.125",model_bin,HASH,"CPU PyTorch scene-aware reference, not a game route",["color","depth","history","motion","reset","validity"]),
        ("conventional","Independent rendered target",sha(dataset/"dataset.json"),None,"paired high-quality original scene render; not a post-process",["scene"])]
    roots=[];receipts=[]
    for kind,name,binary,modelhash,route,features in specs:
        root=out/kind;root.mkdir();roots.append(root)
        receipts.append({"schema":SCHEMA,"plan_sha256":canonical_hash(p),"provider":{"kind":kind,"name":name,"version":"frozen-2026-12-02","binary_sha256":binary,"model_sha256":modelhash,"hardware":"CPU synthetic replay","driver":"none","precision":"FP32","license_basis":"original CC0 render corpus and project model","route":route,"input_features":sorted(features)},"runs":[]})
    for c,a in zip(cases,p["cases"]):
        with np.load(dataset/c["file"],allow_pickle=False) as z:
            f,_=feat(z)
            x=z["input"].astype("f4")
            # Inference sees source-only features, never the paired target.
            xt=torch.from_numpy(np.ascontiguousarray(x.transpose(0,3,1,2)))
            ft=torch.from_numpy(np.ascontiguousarray(f.transpose(0,3,1,2)))
            with torch.no_grad():y=model(ft,xt).numpy().transpose(0,2,3,1).copy()
            target=z["target"].astype("f4")
            assert np.isfinite(y).all() and y.shape==x.shape and np.any(y!=x)
        for root,r,v in zip(roots,receipts,(x,y,target)):
            file=root/(a["id"]+".npy");np.save(file,v,allow_pickle=False)
            row={k:a[k] for k in ("id","input_sha256","settings_sha256","output_extent","frames","reset_indices")}
            r["runs"].append({**row,"output_sha256":sha(file),"aligned":True,"status":"complete"})
    for root,r in zip(roots,receipts):
        receipt(p,r)
        (root/"receipt.json").write_text(json.dumps(r,indent=2)+"\n")
    # The central pipeline already performs the full visual review. Only
    # standalone callers need an additional independently rendered report.
    if not render_review:return p
    result=evaluate(p,roots,receipts,out/"review")
    # Verify a non-vacuous result on the actual frozen candidate and target.
    assert len(result["rows"])==len(p["cases"])
    errors=[]
    for c in result["rows"]:
        for f in c["frames"]:
            rows=f["metrics"];candidate=next(r for r in rows if r["provider_index"]==1 and "vs_references" in r)
            ref=next(r for r in candidate["vs_references"] if r["kind"]=="conventional")
            base=next(r for r in rows if r["provider_index"]==2 and "vs_identity" in r)
            errors.append((base["vs_identity"]["rgb_mae"],ref["metrics"]["rgb_mae"]))
    assert errors and sum(x for x,y in errors)>0
    print("campaign_fixture_summary="+json.dumps({"model_sha256":HASH,"cases":len(cases),"frames":len(errors),"mean_source_target_mae":float(np.mean([x for x,y in errors])),"mean_model_target_mae":float(np.mean([y for x,y in errors])),"official_reference_executed":False,"physical_performance_measured":False,"runtime_approved":False}),flush=True)
if __name__=="__main__":
    a=argparse.ArgumentParser()
    for n in ("dataset","weights","out"):a.add_argument(n,type=Path)
    x=a.parse_args();run(x.dataset,x.weights,x.out)
