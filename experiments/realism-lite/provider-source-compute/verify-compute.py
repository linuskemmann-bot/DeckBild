"""Exact full-frame parity, execution markers and genuine fixture retirement."""
import hashlib,json,sys
from pathlib import Path
def require(ok,why):
    if not ok:raise ValueError(why)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
root=Path(sys.argv[1])
rows=[]
for w in (64,80):
    for variant in ("reference","compute"):
        log=(root/f"{variant}-{w}.log").read_text(encoding="utf-8-sig")
        require(log.count("V2_SOURCE_FSR_FIXTURE_PASS 4 fixture_only=1 runtime_approved=0")==1,"fixture result")
        require("adapter_vendor=5140" in log and "physical_amd_requested=0" in log,"WARP identity")
        require(log.count("retired=1 input_unchanged=1")==4,"retirement and source identity")
        expected=4 if variant=="compute" and w==64 else 0
        require(log.count("DECKBILD_RESEARCH_COMPUTE_RECORDED")==expected,"actual backend copy count")
        require(log.count("DECKBILD_RESEARCH_COMPUTE_SCHEDULED")==expected,"copy schedule count")
        require(log.count("DECKBILD_RESEARCH_COMPUTE_BYPASS")==(4 if variant=="compute" and w==80 else 0),"bypass count")
    for frame in range(4):
        a,b=[root/f"{v}-{w}-{frame}.f32" for v in ("reference","compute")]
        require(a.stat().st_size==b.stat().st_size==w*2*128*16,"frame bytes")
        require(sha(a)==sha(b),"full frame parity "+str(w)+"/"+str(frame))
        rows.append({"width":w,"frame":frame,"compute_recorded":w==64,"sha256":sha(a)})
        a.unlink();b.unlink()
(root/"parity.json").write_text(json.dumps({"schema":"deckbild-source-compute-parity-v1","rows":rows,
"full_frame_pairs":8,"compute_frames":4,"bypass_frames":4,"fixture_only":True,"runtime_approved":False,
"physical_game_approved":False,"physical_hardware_attested":False},indent=2)+"\n")
print("V2_SOURCE_COMPUTE_PARITY_PASS 8 pairs 4 compute 4 bypass",flush=True)
