"""Phase 11: fixed-cost robustness to legitimate loss of temporal history.

This is research, not a game route. The perturbation is an exact ABI subset:
zero reprojected RGB and history validity, never invent motion/target features.
Keep evaluation correspondences intact (they are teacher-only metrics).
Train and select on existing train/validation splits, then evaluate on historical
test and separately archived moving-light regression clips. No claim of a new
blind scene or of actual Steam Deck performance. Freeze before opening test.
"""
import argparse,json
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
from residual_context_train import restore
from robust_temporal import Guard,evaluate,stats,seq_cases,risk_loss
from quality_ladder_train import FACT,gate,identity_copy
from sequence_dataset import sha,validate
from reference_replay import dump

BASE_SHA="02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"
MODES=("clean","periodic","region","none")
def perturb(case,mode):
    name,(x,y,f,idx,mask),ids=case
    assert mode in MODES and f.shape[1]==11 and len(x)==len(f)
    if mode=="clean":return case
    z=f.clone()
    t,_,h,w=z.shape
    drop=torch.zeros((t,1,h,w),dtype=torch.bool,device=z.device)
    if mode=="none":drop[:]=True
    elif mode=="periodic":drop[1::2]=True
    else:
        # Moving rectangle; aligned to the current frame grid. Deterministic
        # and target-independent, not a model-derived confidence threshold.
        for i in range(1,t):
            left=(w//5*i)%(max(1,w-w//2))
            top=(h//7*i)%(max(1,h-h//2))
            drop[i,:,top:top+h//2,left:left+w//2]=True
    z[:,6:10]=torch.where(drop,torch.zeros_like(z[:,6:10]),z[:,6:10])
    assert torch.equal(z[:,:6],f[:,:6]) and torch.equal(z[:,10:],f[:,10:])
    assert torch.all(z[:,6:9][(z[:,9:10]==0).expand(-1,3,-1,-1)]==0)
    return name+"-"+mode,(x,y,z,idx,mask),ids

def grouped(cases):
    return {mode:[perturb(c,mode) for c in cases] for mode in MODES}

def assess(model,groups):
    result={}
    for mode,cases in groups.items():
        rr=evaluate(model,cases)
        result[mode]={"rows":rr,"stats":stats(rr),"gate":gate(rr)}
    return result

def score(result):
    # Equal weight by perturbation mode, not by number of pixels.
    return sum(sum(r["mae"]+.5*r["temporal"] for r in a["rows"])/len(a["rows"]) for a in result.values())/len(result)

def passes(result,baseline):
    # Preserve all original per-mode gates and compare each mode to the actual
    # frozen candidate, rather than gaining solely against no correction.
    checks={m:bool(v["gate"]["passed"] and
        v["stats"]["max_temporal_delta"]<=.00025 and
        sum(r["mae"] for r in v["rows"])<=sum(r["mae"] for r in baseline[m]["rows"]) and
        v["stats"]["max_temporal_delta"]<=baseline[m]["stats"]["max_temporal_delta"]+.00005)
        for m,v in result.items()}
    return {"modes":checks,"passed":all(checks.values()) and score(result)<score(baseline)}

def train(dataset,archive,out,steps):
    torch.manual_seed(40120);torch.set_num_threads(2);torch.use_deterministic_algorithms(True,warn_only=True)
    out.mkdir(parents=True,exist_ok=False)
    path=archive/"blend"/"blend-0.125.npz";assert sha(path)==BASE_SHA
    manifest=validate(dataset)
    tr=seq_cases(dataset,"train")
    va=seq_cases(dataset,"validation")
    assert set(c[0] for c in tr).isdisjoint(c[0] for c in va)
    groups=grouped(tr+[identity_copy(c) for c in tr])
    vg=grouped(va+[identity_copy(c) for c in va])
    base=Guard(restore(path,(1,4)),.1,False)
    baseline=assess(base,vg)
    report={"schema":1,"runtime_approved":False,"actual_game_route":False,
            "starting_sha256":BASE_SHA,"dataset_sha256":sha(dataset/"dataset.json"),
            "parameters":1107,"dilations":[1,4],"steps_per_candidate":steps,
            "train_cases":[c[0] for c in tr],"validation_cases":[c[0] for c in va],
            "modes":list(MODES),"baseline":baseline,"candidates":{}}
    schedule=np.random.default_rng(40120).integers(0,2**31-1,size=steps)
    # Same training examples/steps, same initialization, distinct trust-region
    # strength. No changes to network ABI or the existing runtime guard.
    for name,trust in (("robust-light",.2),("robust-preserve",1.0)):
        model=restore(path,(1,4));model.train();guard=Guard(model,.1,False)
        opt=torch.optim.AdamW(model.parameters(),lr=.00012)
        for i,k in enumerate(schedule):
            mode=MODES[i%len(MODES)]
            g=groups[mode];c=g[int(k)%len(g)]
            _,d,ids=c;x,y,f,idx,mask=d
            opt.zero_grad(set_to_none=True)
            pred=guard(f,x);a,t=FACT["BASE"]["losses"](pred,x,y,idx,mask)
            _,it=FACT["BASE"]["losses"](x,x,y,idx,mask)
            worst,quiet,_=risk_loss(pred,d,ids)
            with torch.no_grad():old=base(f,x)
            loss=a+.8*t+3*F.relu(t-it-.0001)+worst+.35*quiet+trust*(pred-old).abs().mean()
            assert torch.isfinite(loss)
            loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step()
        model.eval();weights={k:v.detach().numpy() for k,v in model.state_dict().items()}
        assert sum(v.size for v in weights.values())==1107 and all(np.isfinite(v).all() for v in weights.values())
        q=out/(name+".npz");np.savez_compressed(q,**weights)
        results=assess(guard,vg)
        report["candidates"][name]={"sha256":sha(q),"parameters":1107,"trust":trust,
                                    "validation":results,"promotion_gate":passes(results,baseline),"score":score(results)}
        print("candidate="+name+" score="+str(score(results)),flush=True)
    eligible=[n for n,v in report["candidates"].items() if v["promotion_gate"]["passed"]]
    report["selected"]=min(eligible,key=lambda n:report["candidates"][n]["score"]) if eligible else None
    dump(out/"frozen.json",report)
    # Only now open test clips. Prior phase10 holdout is a historical
    # regression suite, not a newly blind corpus.
    test=seq_cases(dataset,"test")
    old=[]
    for p in sorted(archive.glob("blend-light-*/dataset")):old+=seq_cases(p,"test",True)
    assert len(old)==2 and len({c[0] for c in old})==2
    assert set(c[0] for c in tr+va).isdisjoint(c[0] for c in test+old)
    assert len({c[0] for c in test+old})==len(test+old)
    result={"runtime_approved":False,"actual_game_route":False,"selected":report["selected"],
            "historical_test_cases":[c[0] for c in test],"moving_light_regression_cases":[c[0] for c in old],
            "suites":{}}
    for suite,cases in (("historical",test),("moving_light",old)):
        gs=grouped(cases+[identity_copy(c) for c in cases])
        base_result=assess(base,gs);row={"baseline":base_result,"candidates":{}}
        for name,v in report["candidates"].items():
            q=out/(name+".npz");assert sha(q)==v["sha256"]
            a=assess(Guard(restore(q,(1,4)),.1,False),gs)
            row["candidates"][name]={"results":a,"gate":passes(a,base_result)}
        result["suites"][suite]=row
    n=result["selected"]
    result["all_research_gates_pass"]=bool(n and all(s["candidates"][n]["gate"]["passed"] for s in result["suites"].values()))
    dump(out/"regression.json",result)
    # Small summary for the CI log, full data retained as artifact.
    brief={"selected":n,"all_research_gates_pass":result["all_research_gates_pass"],
           "validation":{k:{"score":v["score"],"gate":v["promotion_gate"],"sha256":v["sha256"]} for k,v in report["candidates"].items()},
           "suites":{k:{"baseline":{m:v["stats"] for m,v in s["baseline"].items()},
               "candidates":{n:{"gate":v["gate"],"modes":{m:a["stats"] for m,a in v["results"].items()}} for n,v in s["candidates"].items()}} for k,s in result["suites"].items()}}
    dump(out/"summary.json",brief)
    print("history_robustness_json="+json.dumps(brief,allow_nan=False),flush=True)

if __name__=="__main__":
    a=argparse.ArgumentParser()
    for n in ("dataset","archive","out"):a.add_argument(n,type=Path)
    a.add_argument("--steps",type=int,default=200)
    x=a.parse_args();assert 1<=x.steps<=1000
    train(x.dataset,x.archive,x.out,x.steps)
