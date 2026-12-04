"""V11 actual fixed-ABI training from qualified V10; no game data or runtime activation."""
import argparse,json
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
from residual_context_train import restore
from robust_temporal import Guard,evaluate,stats,seq_cases,fresh_cases,risk_loss
from temporal_refine import newcases
from guarded_finetune import newclips,objective
from guarded_blend import newtest
from quality_ladder_train import FACT,gate,identity_copy
from light_conditioning import load
from sequence_dataset import sha,validate
from reference_replay import dump
V10="02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"
def cases(root,split):
    result=[];receipts=[]
    for p in sorted(root.glob("v11-light-*/dataset")):
        m=json.loads((p/"dataset.json").read_text());assert len(m["clips"])==1
        c=m["clips"][0]
        if c["split"]!=split:continue
        validate(p,partial=True)
        assert c["license"]=="CC0-1.0" and c["family"].startswith("v11-") and c["shape"][0]==6
        result+=seq_cases(p,split,True);receipts.append({k:c[k] for k in ("clip_id","family","seed","split","sha256","shape","license")})
    assert len(result)==2 and len({c["family"] for c in receipts})==2
    return result,receipts
def loss(model,base,c,w,detail):
    l=objective(model,base,c,w)
    if not detail:return l
    _,d,_=c;x,y,f,_,_=d
    pred=Guard(model,.1,False)(f,x)
    focus=1+3*((y-x).abs().mean(1)/.08).clamp(0,1)
    return l+detail*((pred-y).abs().mean(1)*focus).mean()
def score(r):return sum(x["mae"]+.5*x["temporal"] for x in r)
def run(dataset,light,prior,refine,finetune,canal,fresh,weights,out,steps):
    assert 1<=steps<=2000 and sha(weights)==V10
    torch.manual_seed(28190);torch.set_num_threads(2);torch.use_deterministic_algorithms(True,warn_only=True)
    out.mkdir(parents=True,exist_ok=False)
    base=Guard(restore(weights,(1,4)),.1,False)
    train,train_receipt=cases(fresh,"train");val_new,val_receipt=cases(fresh,"validation")
    old_train=[c for c,h in load(light/"train","train")[0]]
    temporal=seq_cases(dataset,"train")
    groups=[old_train,temporal,train,[identity_copy(c) for c in temporal+train]]
    val=[c for c,h in load(light/"validation","validation")[0]]+seq_cases(dataset,"validation")+fresh_cases(prior,"validation")+newcases(refine,"validation")+newclips(finetune,"validation")+val_new+[identity_copy(c) for c in val_new]
    assert not {c[0] for g in groups for c in g}&{c[0] for c in val}
    schedule=np.random.default_rng(28190).integers(0,2**31-1,size=steps)
    baseline_rows=evaluate(base,val);baseline_score=score(baseline_rows)
    report={"schema":"runway-v11-development-v1","runtime_approved":False,"starting_sha256":V10,"steps_per_variant":steps,"parameters":1107,"dilation":[1,4],"guard":{"cap":.1,"edge":False},"training_cases":[c[0] for g in groups for c in g],"validation_cases":[c[0] for c in val],"new_train":train_receipt,"new_validation":val_receipt,"models":{"v10":{"sha256":V10,"rows":baseline_rows,"stats":stats(baseline_rows),"gate":gate(baseline_rows)}}}
    models={"v10":base}
    for name,w,detail in (("balanced",2.,0.),("temporal",6.,0.),("detail",4.,.35)):
        model=restore(weights,(1,4));model.train();opt=torch.optim.AdamW(model.parameters(),lr=.00012)
        for i,k in enumerate(schedule):
            g=groups[i%len(groups)];c=g[int(k)%len(g)]
            opt.zero_grad(set_to_none=True);l=loss(model,base,c,w,detail)
            assert torch.isfinite(l);l.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step()
        model.eval();a={k:v.detach().numpy() for k,v in model.state_dict().items()}
        assert sum(v.size for v in a.values())==1107 and all(np.isfinite(v).all() for v in a.values())
        p=out/(name+".npz");np.savez_compressed(p,**a);models[name]=Guard(model,.1,False)
        r=evaluate(models[name],val);st=stats(r);g=gate(r)
        report["models"][name]={"sha256":sha(p),"parameters":1107,"temporal_weight":w,"detail_weight":detail,"rows":r,"stats":st,"gate":g,"headroom_pass":st["max_temporal_delta"]<=.00025,"beats_v10":score(r)<baseline_score}
    eligible=[n for n in models if n!="v10" and report["models"][n]["gate"]["passed"] and report["models"][n]["headroom_pass"] and report["models"][n]["beats_v10"]]
    report["selected"]=min(eligible,key=lambda n:score(report["models"][n]["rows"])) if eligible else None
    dump(out/"frozen.json",report)
    blind,blind_receipt=cases(fresh,"test")
    assert len({c["family"] for c in train_receipt+val_receipt+blind_receipt})==6
    assert len({c["seed"] for c in train_receipt+val_receipt+blind_receipt})==6
    blind=blind+[identity_copy(c) for c in blind]
    regression=[c for c,h in load(light/"test","test")[0]]+seq_cases(dataset,"test")+fresh_cases(prior,"test")+newcases(refine,"test")+newclips(finetune,"test")+newtest(canal)
    result={"schema":"runway-v11-blind-v1","runtime_approved":False,"selected":report["selected"],"new_test":blind_receipt,"models":{}}
    for name in ["v10"]+([report["selected"]] if report["selected"] else []):
        if name!="v10":
            p=out/(name+".npz");assert sha(p)==report["models"][name]["sha256"]
            model=Guard(restore(p,(1,4)),.1,False)
        else:model=base
        r=evaluate(model,blind);rr=evaluate(model,regression)
        result["models"][name]={"fresh":r,"fresh_stats":stats(r),"fresh_gate":gate(r),"regression":rr,"regression_stats":stats(rr),"regression_gate":gate(rr)}
    n=report["selected"];result["candidate_quality_pass"]=bool(n and result["models"][n]["fresh_gate"]["passed"] and result["models"][n]["regression_gate"]["passed"] and score(result["models"][n]["fresh"])<score(result["models"]["v10"]["fresh"]) and score(result["models"][n]["regression"])<=score(result["models"]["v10"]["regression"]))
    dump(out/"blind.json",result)
    print("RUNWAY_V11_SUMMARY "+json.dumps({"selected":n,"quality_pass":result["candidate_quality_pass"],"validation":{k:{"stats":v["stats"],"gate":v["gate"]["passed"]} for k,v in report["models"].items()},"blind":{k:{"fresh":v["fresh_stats"],"regression":v["regression_stats"]} for k,v in result["models"].items()}},allow_nan=False),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("dataset","light","prior","refine","finetune","canal","fresh","weights","out"):p.add_argument(n,type=Path)
    p.add_argument("--steps",type=int,default=480);a=p.parse_args()
    run(a.dataset,a.light,a.prior,a.refine,a.finetune,a.canal,a.fresh,a.weights,a.out,a.steps)
