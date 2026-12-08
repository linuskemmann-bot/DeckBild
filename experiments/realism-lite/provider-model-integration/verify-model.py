"""Require standalone V11 == SDK V11, and nontrivial changes vs original FSR."""
import hashlib,json,sys
from pathlib import Path
def req(v,why):
    if not v:raise ValueError(why)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
r=Path(sys.argv[1]);rows=[]
labels=["pack","stem","depth1","mix1","depth4","mix4","residual","guard","compose"]
for w in (64,80):
    for mode in ("plain","standalone","internal"):
        log=(r/f"{mode}-{w}.log").read_text(encoding="utf-8-sig")
        req(log.count("V2_SOURCE_FSR_FIXTURE_PASS 4 fixture_only=1 runtime_approved=0")==1,"fixture result")
        req("adapter_vendor=5140" in log and "physical_amd_requested=0" in log and "source_provider=3.1.4" in log,"provider/adapter")
        req(log.count("retired=1 input_unchanged=1")==4,"retirement and input")
        n=4 if mode=="internal" and w==64 else 0
        req(log.count("DECKBILD_RESEARCH_V11_SCHEDULED_9")==n,"scheduled batch")
        req(log.count("DB_V11_RECORDED ")==9*n,"actual compute count")
        for label in labels:req(log.count("DB_V11_RECORDED DB_V11_"+label+"\n")==n,"stage "+label)
        req(log.count("DECKBILD_RESEARCH_V11_BYPASS")==(4 if mode=="internal" and w==80 else 0),"bypass")
        req(log.count("DB_V11_STANDALONE_RECORDED_9")==(4 if mode=="standalone" and w==64 else 0),"standalone")
    for f in range(4):
        paths=[r/f"{m}-{w}-{f}.f32" for m in ("plain","standalone","internal")]
        req(all(p.stat().st_size==w*2*128*16 for p in paths),"frame bytes")
        a,b,c=map(sha,paths)
        req(b==c,"internal vs standalone full frame mismatch")
        req((a!=b)==(w==64),"active correction or bypass mismatch")
        rows.append({"width":w,"frame":f,"plain_sha256":a,"standalone_sha256":b,"internal_sha256":c,"model_active":w==64})
        for p in paths:p.unlink()
(r/"parity.json").write_text(json.dumps({"schema":"deckbild-source-v11-parity-v1","rows":rows,"full_frame_pairs":8,
"actual_model_jobs":36,"active_frames":4,"bypass_frames":4,"rendered_frames":24,
"reset_only":True,"fixture_only":True,"runtime_approved":False,"physical_game_approved":False},indent=2)+"\n")
print("V2_SOURCE_V11_PARITY_PASS 8 pairs 36 jobs 4 active 4 bypass")
