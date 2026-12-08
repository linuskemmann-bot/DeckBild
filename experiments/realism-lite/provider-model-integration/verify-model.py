"""Require standalone V11 == SDK V11, and nontrivial changes vs original FSR."""
import hashlib,json,re,sys
from pathlib import Path

LABELS=("pack","stem","depth1","mix1","depth4","mix4","residual","guard","compose")
SCHEDULE="DECKBILD_RESEARCH_V11_SCHEDULED_9"
BYPASS="DECKBILD_RESEARCH_V11_BYPASS"
RECORDED="DB_V11_RECORDED DB_V11_"
MODES=("plain","standalone","internal")

def req(v,why):
    if not v:raise ValueError(why)

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def verify_log(log,w,mode):
    req(log.count("V2_SOURCE_FSR_FIXTURE_PASS 4 fixture_only=1 runtime_approved=0")==1,"fixture result")
    req("adapter_vendor=5140" in log and "physical_amd_requested=0" in log and "source_provider=3.1.4" in log,"provider/adapter")
    frames=re.findall(r"^SOURCE_FRAME (\d+) reset=(\d+) retired=1 input_unchanged=1$",log,re.M)
    req(frames==[(str(i),str(int(i%2==0))) for i in range(4)],"frame order, retirement and input")
    tokens=[line for line in log.splitlines() if SCHEDULE in line or BYPASS in line or "DB_V11_RECORDED " in line]
    expected=[]
    if mode=="internal":
        expected=([SCHEDULE]+[RECORDED+x for x in LABELS])*4 if w==64 else [BYPASS]*4
    req(tokens==expected,"provider stage sequence")
    req(log.count("DB_V11_STANDALONE_RECORDED_9")== (4 if mode=="standalone" and w==64 else 0),"standalone")

def main(r):
    rows=[];errors=[];paths=[]
    for w in (64,80):
        for mode in MODES:
            try:verify_log((r/f"{mode}-{w}.log").read_text(encoding="utf-8-sig"),w,mode)
            except (OSError,ValueError) as e:errors.append(f"{mode}-{w}: {e}")
        for f in range(4):
            files=[r/f"{m}-{w}-{f}.f32" for m in MODES];paths.extend(files)
            row={"width":w,"frame":f,"model_expected":w==64}
            try:
                req(all(p.stat().st_size==w*2*128*16 for p in files),"frame bytes")
                a,b,c=map(sha,files)
                row.update(plain_sha256=a,standalone_sha256=b,internal_sha256=c,internal_exact=b==c,expected_difference=(a!=b)==(w==64))
                req(b==c,"internal vs standalone full frame mismatch")
                req((a!=b)==(w==64),"active correction or bypass mismatch")
            except (OSError,ValueError) as e:errors.append(f"{w}-{f}: {e}")
            rows.append(row)
    report={"schema":"deckbild-source-v11-parity-v1","status":"failed" if errors else "passed","rows":rows,"errors":errors,"full_frame_pairs":sum(row.get("internal_exact") is True for row in rows),"reset_only":True,"fixture_only":True,"runtime_approved":False,"physical_game_approved":False}
    if not errors:
        report.update(actual_model_jobs=36,active_frames=4,bypass_frames=4,rendered_frames=24)
        for row in rows:row["model_active"]=row["model_expected"]
    (r/"parity.json").write_text(json.dumps(report,indent=2)+"\n")
    req(not errors,"; ".join(errors))
    for p in paths:p.unlink()
    print("V2_SOURCE_V11_PARITY_PASS 8 pairs 36 jobs 4 active 4 bypass")

if __name__=="__main__":main(Path(sys.argv[1]))
