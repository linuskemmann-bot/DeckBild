"""Depth-guided frozen-model quality ablation, validation-only selection.
Historical holdouts are regression only. Fresh original rendered clips
are loaded only after the selection has been frozen.
"""
import argparse,json
from pathlib import Path
import torch
from depth_guided_residual import GuidedGuard
from residual_context_train import restore
from robust_temporal import Guard,evaluate,stats,seq_cases,fresh_cases
from temporal_refine import newcases
from guarded_finetune import newclips
from guarded_blend import newtest
from quality_ladder_train import gate,identity_copy
from light_conditioning import load
from sequence_dataset import sha
from reference_replay import dump
HASH="02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"

def score(rows):
    return sum(r["mae"]+.5*r["temporal"] for r in rows)

def fresh_depth(root):
    cases=[]
    for p in sorted(root.glob("depth-edge-*/dataset")):
        cases+=seq_cases(p,"test",True)
    assert len(cases)==2 and len({c[0] for c in cases})==2
    return cases+[identity_copy(c) for c in cases]

def summary(model,cases):
    with torch.no_grad():r=evaluate(model,cases)
    return {"rows":r,"stats":stats(r),"gate":gate(r),"score":score(r)}

def run(dataset,light,prior,refine,finetune,blend,fresh,weights,out):
    torch.set_num_threads(2);out.mkdir(parents=True,exist_ok=False)
    path=weights/"blend-0.125.npz";assert sha(path)==HASH
    m=restore(path,(1,4))
    control=Guard(m,.1,False)
    models={"baseline":control}
    configs={"baseline":{"strength":0.0,"threshold":.05}}
    for a in (.25,.5,1.):
        for t in (.015,.04,.08):
            name=f"guide-{a:g}-{t:g}"
            models[name]=GuidedGuard(m,a,t);configs[name]={"strength":a,"threshold":t}
    validation=[c for c,h in load(light/"validation","validation")[0]]+seq_cases(dataset,"validation")+fresh_cases(prior,"validation")+newcases(refine,"validation")+newclips(finetune,"validation")
    assert len({c[0] for c in validation})==len(validation)
    report={"runtime_approved":False,"model_sha256":HASH,"weights_changed":False,"validation_cases":[c[0] for c in validation],"options":{}}
    for n,opt in models.items():
        report["options"][n]={**summary(opt,validation),"config":configs[n]}
    base=report["options"]["baseline"]
    # A challenger must meet all established gates AND improve validation
    # aggregate, while not worsening the worst temporal or material delta.
    eligible=[n for n in models if n!="baseline" and report["options"][n]["gate"]["passed"]
              and report["options"][n]["score"]<base["score"]
              and report["options"][n]["stats"]["max_temporal_delta"]<=base["stats"]["max_temporal_delta"]
              and report["options"][n]["stats"]["worst_material_delta"]<=base["stats"]["worst_material_delta"]]
    report["selected"]=min(eligible,key=lambda n:report["options"][n]["score"]) if eligible else None
    dump(out/"frozen.json",report)
    b=fresh_depth(fresh)
    regression=[c for c,h in load(light/"test","test")[0]]+seq_cases(dataset,"test")+fresh_cases(prior,"test")+newcases(refine,"test")+newclips(finetune,"test")+newtest(blend)
    assert not {c[0] for c in validation}&{c[0] for c in b+regression}
    assert not {c[0] for c in b}&{c[0] for c in regression}
    result={"runtime_approved":False,"selected":report["selected"],"model_sha256":HASH,"models":{}}
    for n in sorted({"baseline"}|({report["selected"]} if report["selected"] else set())):
        result["models"][n]={"fresh":summary(models[n],b),"regression":summary(models[n],regression)}
    n=report["selected"];base=result["models"]["baseline"]
    result["challenger_pass"]=bool(n and all(result["models"][n][s]["gate"]["passed"]
        and result["models"][n][s]["score"]<=base[s]["score"]
        and result["models"][n][s]["stats"]["max_temporal_delta"]<=base[s]["stats"]["max_temporal_delta"]
        for s in ("fresh","regression")))
    dump(out/"blind.json",result)
    print("depth_guided_summary="+json.dumps({"selected":n,"challenger_pass":result["challenger_pass"],
         "validation":{k:{"stats":v["stats"],"gate":v["gate"],"score":v["score"]} for k,v in report["options"].items()},
         "test":{k:{s:{"stats":v[s]["stats"],"gate":v[s]["gate"],"score":v[s]["score"]} for s in ("fresh","regression")} for k,v in result["models"].items()}},allow_nan=False),flush=True)
if __name__=="__main__":
    a=argparse.ArgumentParser()
    for n in ("dataset","light","prior","refine","finetune","blend","fresh","weights","out"):a.add_argument(n,type=Path)
    x=a.parse_args();run(x.dataset,x.light,x.prior,x.refine,x.finetune,x.blend,x.fresh,x.weights,x.out)
