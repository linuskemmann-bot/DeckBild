"""Unpublished Host review: one device-proven MotionFormat correction.
LAB 0.4.56 is unchanged. No runtime/model approval."""
import json,sys,zipfile
from pathlib import Path
from build_fixed_pair import pack,check,sha,manifest
deck,lab,review,out=map(Path,sys.argv[1:5]);revision=sys.argv[5]
check(sha(deck.read_bytes())=="cb9cbf07845c6a9e8992c43fb4e0eea2147136489578bcfd6b87e10e9898eb6c","exact published Host")
check(sha(lab.read_bytes())=="d8111434c101ce057453aaa0b54784aa3b9569283cd5566edfbca274387f36e0","exact published Lab")
dll=(review/"OptiScaler.dll").read_bytes();digest=sha(dll)
check(digest==(review/"OptiScaler.sha256").read_text().strip(),"DLL digest")
e=json.loads((review/"evidence.json").read_text(encoding="utf-8-sig"))
check(e["host_commit"]==revision and e["actual_game_route"] is False and e["runtime_approved"] is False,"source provenance")
check(b"stage=live_readback_identity run=%s build="+revision.encode() in dll and b"stage=live_texture_rejection revision=1" in dll,"diagnostic DLL")
old_digest="a04badb90ad830bc06d59ed6d46319375644eb3c30de8842e1a1efe9a62cba77"
old_id="realism-0.9.5-"+old_digest[:12];new_id="realism-0.9.5-"+digest[:12]
old_origin="https://github.com/linuskemmann-bot/DeckBild/actions/runs/47528114974"
new_origin="https://github.com/linuskemmann-bot/DeckBild/actions/runs/"+sys.argv[6]
def once(s,a,b):
    check(s.count(a)==1,"anchor "+str(a)[:100]);return s.replace(a,b)
dp="DeckBild/"
with zipfile.ZipFile(deck) as d:
    check(sha(d.read(dp+"realism/OptiScaler.dll"))==old_digest,"old DLL")
    dc={dp+"realism/OptiScaler.dll":dll}
    for p in ("py_modules/realism_pin.py","py_modules/deckyscaler/domain/library.py","py_modules/deckyscaler/application/patcher.py"):
        b=d.read(dp+p);b=once(b,old_id.encode(),new_id.encode());b=once(b,old_digest.encode(),digest.encode())
        if not p.endswith("patcher.py"):b=once(b,old_origin.encode(),new_origin.encode())
        dc[dp+p]=b
    pin=d.read(dp+"py_modules/live_identity_pin.py")
    pin=once(pin,b"a6309898ede4cce39ddc465e835823da96b1eb98",revision.encode());pin=once(pin,old_digest.encode(),digest.encode())
    dc[dp+"py_modules/live_identity_pin.py"]=pin
    candidate=json.loads(d.read(dp+"realism/candidate.json"))
    check(all(candidate[k] is False for k in ("default_enabled","actual_game_route","runtime_approved","model_execution","installation_approved")),"no approval")
    candidate.update(component_id=new_id,dll_sha256=digest,experiment_commit=revision)
    dc[dp+"realism/candidate.json"]=json.dumps(candidate,indent=2).encode()
    dc[dp+"realism/README.txt"]=b"Unpublished targeted review: support exact device-observed R16G16_FLOAT flags 37 with existing explicit same-list states, lease and retirement checks. No model execution or physical device approval.\n"
    for name in ("package.json","plugin.json"):
        dc[dp+name]=manifest(d.read(dp+name),"0.3.94","0.3.95")
    out.mkdir(parents=True,exist_ok=False)
    pack(deck,out/"DeckBild-0.3.95.zip","DeckBild",dc,{})
    print("FLAG37_HOST",json.dumps({"host_changed":sorted(dc),"lab_changed":[],"revision":revision,"dll_sha":digest,"published":False}),flush=True)
(out/"SHA256SUMS").write_text(sha((out/"DeckBild-0.3.95.zip").read_bytes())+"  DeckBild-0.3.95.zip\n")
