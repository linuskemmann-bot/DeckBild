#!/usr/bin/env python3
"""Read-only synthetic hardware comparison; no install, no game hooks."""
import argparse, hashlib, json, math, os, platform, re, statistics, subprocess, sys
from pathlib import Path
from datetime import datetime, timezone

MODES={
    "baseline":{},
    "tiled_fp32":{"DECKBILD_TILED_INFER":"1"},
    "scalar_int8":{"DECKBILD_MIXED_INFER":"1"},
    "dot4":{"DECKBILD_DOT4_INFER":"1"},
    "tiled_composite":{"DECKBILD_TILED_COMPOSITE":"1"},
}
SKIP_DOT4={"DOT4 extension unavailable","DOT4 feature unavailable","hardware DOT4 acceleration not reported"}
STAGES=("downsample_including_reuse_barriers","inference","temporal","hybrid","total")

def parse(output,factor):
    def one(prefix):
        matches=[l[len(prefix):] for l in output.splitlines() if l.startswith(prefix)]
        if len(matches)!=1: raise ValueError("missing/ambiguous "+prefix)
        return matches[0]
    device=one("device_identity=")
    if not re.fullmatch(r"[0-9]+:[0-9]+:[0-9]+:[0-9]+",device):raise ValueError("device identity")
    result=json.loads(one("chain_benchmark_json="))
    if result["full"]!=[1280,800] or result["low"]!=[1280//factor,800//factor] or result["samples"]!=30 or result["warmup"]!=5:raise ValueError("workload mismatch")
    for stage in STAGES:
        stat=result[stage]; vals=[stat[k] for k in ("min_ms","median_ms","p95_ms","max_ms")]
        if not all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>=0 for v in vals) or vals!=sorted(vals):raise ValueError("invalid timestamps")
    if result["total"]["median_ms"]<=0:raise ValueError("zero total")
    return device,result,one("inference_mode="),one("composition_mode=")

def verify(root):
    for line in (root/"SHA256SUMS").read_text().splitlines():
        digest,name=line.split("  ",1)
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+",name) or not re.fullmatch(r"[a-f0-9]{64}",digest):raise ValueError("manifest")
        p=root/name
        if not p.is_file() or p.is_symlink() or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:raise ValueError("checksum: "+name)

def compare(root,output,software=False):
    verify(root)
    if platform.machine()!="x86_64":raise ValueError("x86_64 only")
    output.mkdir(exist_ok=False)
    env={k:v for k,v in os.environ.items() if not k.startswith("DECKBILD_")}
    if not software:
        for k in ("VK_ICD_FILENAMES","VK_DRIVER_FILES","VK_ADD_DRIVER_FILES","VK_INSTANCE_LAYERS","VK_LAYER_PATH","VK_ADD_LAYER_PATH","VK_LOADER_LAYERS_ENABLE","MESA_VK_DEVICE_SELECT","DRI_PRIME"):
            env.pop(k,None)
        env["DECKBILD_REQUIRE_AMD_GPU"]="1"
    commit=(root/"COMMIT.txt").read_text().strip()
    if not re.fullmatch(r"[a-f0-9]{40}",commit):raise ValueError("commit")
    report={"schema":1,"commit":commit,"started_utc":datetime.now(timezone.utc).isoformat(),"kernel":platform.release(),"software_test":software,"complete":False,"runs":[],"skipped":{}}
    device=None
    def save():
        (output/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    try:
        # Alternating order across two resolutions, reverse each sequence.
        for factor in (4,2):
            order=list(MODES)
            for i,mode in enumerate(order+order[::-1]):
                if mode in report["skipped"]:continue
                print(f"factor={factor} mode={mode} pass={i+1}",flush=True)
                result=subprocess.run([str(root/"chain-bench"),str(root),str(factor)],env={**env,**MODES[mode]},capture_output=True,text=True,timeout=90)
                log=result.stdout+"\n"+result.stderr
                (output/f"{factor}-{i:02d}-{mode}.log").write_text(log)
                if result.returncode:
                    if mode=="dot4" and result.stderr.strip() in SKIP_DOT4 and "chain_benchmark_json=" not in log and not any(r["mode"]=="dot4" for r in report["runs"]):
                        report["skipped"][mode]=result.stderr.strip();save();continue
                    raise RuntimeError(f"benchmark failed: {mode} factor={factor}")
                identity,metrics,infer,composition=parse(result.stdout,factor)
                if device is None:device=identity
                if identity!=device:raise ValueError("device changed")
                if not software and (not identity.startswith("4098:") or metrics["device_type"] not in (1,2)):raise ValueError("not physical AMD")
                expected={"baseline":"baseline_fp32","tiled_fp32":"tiled_fp32","scalar_int8":"mixed_int8_scalar","dot4":"mixed_int8_dot4","tiled_composite":"baseline_fp32"}[mode]
                if infer!=expected or composition!=("shared_mask_tile" if mode=="tiled_composite" else "baseline_hybrid"):raise ValueError("wrong variant")
                if mode=="dot4" and not software and "dot4_signed_packed_accelerated=1" not in result.stdout.splitlines():raise ValueError("no accelerated DOT4 proof")
                report["runs"].append({"factor":factor,"mode":mode,"device":identity,"metrics":metrics});save()
        report["summary"]={}
        for factor in (4,2):
            rows=[r for r in report["runs"] if r["factor"]==factor]
            summary={}
            for mode in MODES:
                if mode in report["skipped"]:continue
                chosen=[r["metrics"] for r in rows if r["mode"]==mode]
                if len(chosen)!=2:raise ValueError("incomplete repeat")
                summary[mode]={stage:{"median_of_run_medians_ms":statistics.median(m[stage]["median_ms"] for m in chosen),"worst_run_p95_ms":max(m[stage]["p95_ms"] for m in chosen)} for stage in STAGES}
            report["summary"][str(factor)]=summary
        report["complete"]=True
    finally:save()
    print("hardware_comparison_complete="+str(int(report["complete"])))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--software-test",action="store_true",help="CI only; never qualifies as physical hardware evidence");p.add_argument("--output",type=Path);a=p.parse_args()
    root=Path(__file__).resolve().parent
    output=a.output or root/("DeckBild-Comparison-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S"))
    compare(root,output,a.software_test)
