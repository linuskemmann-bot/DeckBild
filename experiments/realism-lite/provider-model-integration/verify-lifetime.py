"""Independent check of the serial owner fixture across one SDK ring wrap."""
import hashlib,json,re,sys
from pathlib import Path
def req(v,why):
    if not v:raise ValueError(why)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main(r):
    r=Path(r);rows=[]
    for mode in ("lifetime","lifetime-ref"):
        log=(r/f"{mode}.log").read_text(encoding="utf-8-sig")
        req("adapter_vendor=5140" in log and "physical_amd_requested=0" in log and "source_provider=3.1.4" in log,"identity")
        frames=re.findall(r"^SOURCE_FRAME (\d+) reset=(\d+) retired=1 input_unchanged=1$",log,re.M)
        req(frames==[(str(i),str(int(i in (0,2)))) for i in range(20)],"frames")
        req(log.count("V2_SOURCE_V11_LIFETIME_FIXTURE_PASS 20 retired=20 fixture_only=1 runtime_approved=0")==1,"fixture")
        req(log.count("DB_OWNER_PENDING_PASS queued=1 arm_denied=1 dispatch_denied=1 destroy_denied=1 retired=1")==int(mode=="lifetime"),"pending")
        stages=[l for l in log.splitlines() if l.startswith("DB_V11_RECORDED ")]
        expected=["DB_V11_RECORDED DB_V11_"+l for l in ("pack","stem","depth1","mix1","depth4","mix4","residual","guard","compose")]*20
        req(stages==(expected if mode=="lifetime" else []),"stage order")
        req(log.count("DECKBILD_RESEARCH_V11_SCHEDULED_9")==20*int(mode=="lifetime"),"scheduled")
        req(log.count("DB_V11_STANDALONE_RECORDED_9")==20*int(mode=="lifetime-ref"),"reference")
        req("DECKBILD_RESEARCH_V11_BYPASS" not in log,"unexpected bypass")
    for i in range(20):
        a,b=[r/f"{m}-{i}.f32" for m in ("lifetime","lifetime-ref")]
        req(a.stat().st_size==b.stat().st_size==128*128*16,"bytes")
        aa,bb=sha(a),sha(b);req(aa==bb,f"frame mismatch {i}")
        rows.append({"frame":i,"internal_sha256":aa,"reference_sha256":bb})
    build=json.loads((r/"build.json").read_text(encoding="utf-8-sig"))
    result={"schema":"deckbild-source-v11-serial-owner-v1","status":"passed","candidate_sha256":build["candidate_sha256"],"reference_sha256":build["paired_reference_sha256"],"frames":20,"exact_pairs":20,"model_jobs":180,"queued_pending_rejections":3,"runtime_approved":False,"physical_game_approved":False,"rows":rows}
    (r/"lifetime.json").write_text(json.dumps(result,indent=2)+"\n")
    for p in r.glob("lifetime*-*.f32"):p.unlink()
    print("V2_SOURCE_V11_LIFETIME_PASS 20 pairs 180 jobs pending_rejected=3")
if __name__=="__main__":main(sys.argv[1])
