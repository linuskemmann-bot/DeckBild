"""Unpublished review pair: exact published base ZIPs, only diagnostic extension.
No change to the recording gates or runtime/model approval.
"""
import json,sys,zipfile,tempfile,subprocess
from pathlib import Path
from build_fixed_pair import pack,check,sha,manifest
deck,lab,review,out=map(Path,sys.argv[1:5]);revision=sys.argv[5]
check(sha(deck.read_bytes())=="41e87f7ff015e40d6175cf836ad280db351694da9ff53c6c8abfed1c831051a0","exact published Host")
check(sha(lab.read_bytes())=="a1d23d515399e493236b54674e82f7bf9b0dbe687f3c8fa90432ed85fa085305","exact published Lab")
here=Path(__file__).resolve().parent
dll=(review/"OptiScaler.dll").read_bytes();digest=sha(dll)
check(digest==(review/"OptiScaler.sha256").read_text().strip(),"DLL digest")
e=json.loads((review/"evidence.json").read_text(encoding="utf-8-sig"))
check(e["host_commit"]==revision and e["actual_game_route"] is False and e["runtime_approved"] is False,"source provenance")
check(b"stage=live_readback_identity run=%s build="+revision.encode() in dll and b"stage=live_texture_rejection revision=1" in dll,"diagnostic DLL")
old_digest="278063649f43add5864bfc919394755dc22669335dcfbf0d07a203a05f0f75eb"
old_id="realism-0.9.5-"+old_digest[:12];new_id="realism-0.9.5-"+digest[:12]
old_origin="https://github.com/linuskemmann-bot/DeckBild/actions/runs/47515484644"
new_origin="https://github.com/linuskemmann-bot/DeckBild/actions/runs/"+sys.argv[6]
def once(s,a,b):
    check(s.count(a)==1,"anchor "+str(a)[:100]);return s.replace(a,b)
dp="DeckBild/";lp="DeckBild Lab/"
with zipfile.ZipFile(deck) as d,zipfile.ZipFile(lab) as l,tempfile.TemporaryDirectory() as tmp:
    check(sha(d.read(dp+"realism/OptiScaler.dll"))==old_digest,"old DLL")
    hs=Path(tmp)/"host_schema.py";hp=Path(tmp)/"host_parser.py";ls=Path(tmp)/"lab_schema.py"
    hs.write_bytes(d.read(dp+"py_modules/live_readback_schema.py"));hp.write_bytes(d.read(dp+"py_modules/live_readback_parser.py"));ls.write_bytes(l.read(lp+"live_readback_schema.py"))
    subprocess.run([sys.executable,str(here/"prepare-rejection-transport.py"),"--test",str(hs),str(hp),str(ls)],check=True)
    subprocess.run([sys.executable,str(here/"prepare-rejection-transport.py"),"--prepare",str(hs),str(hp),str(ls)],check=True)
    dc={dp+"py_modules/live_readback_schema.py":hs.read_bytes(),dp+"py_modules/live_readback_parser.py":hp.read_bytes(),dp+"realism/OptiScaler.dll":dll}
    lc={lp+"live_readback_schema.py":ls.read_bytes()}
    # The released Lab generator also embeds its version in report creation,
    # the schema allowlist and the identity requirement. Preserve that
    # requirement for both the historical and new versions.
    measurement=l.read(lp+"fixed_measurement.py").decode()
    measurement=once(measurement,'data={"lab_version":"0.4.55"','data={"lab_version":"0.4.56"')
    report=l.read(lp+"fixed_report.py").decode()
    report=once(report,'"0.4.54","0.4.55")','"0.4.54","0.4.55","0.4.56")')
    report=once(report,'.get("lab_version")=="0.4.55"','.get("lab_version") in ("0.4.55","0.4.56")')
    lc[lp+"fixed_measurement.py"]=measurement.encode()
    lc[lp+"fixed_report.py"]=report.encode()

    for p in ("py_modules/realism_pin.py","py_modules/deckyscaler/domain/library.py","py_modules/deckyscaler/application/patcher.py"):
        b=d.read(dp+p);b=once(b,old_id.encode(),new_id.encode());b=once(b,old_digest.encode(),digest.encode())
        if not p.endswith("patcher.py"):b=once(b,old_origin.encode(),new_origin.encode())
        dc[dp+p]=b
    pin=d.read(dp+"py_modules/live_identity_pin.py")
    pin=once(pin,b"163d06ecba04ce2ab8a5d5bd757f08815f4aa35f",revision.encode());pin=once(pin,old_digest.encode(),digest.encode())
    dc[dp+"py_modules/live_identity_pin.py"]=pin
    candidate=json.loads(d.read(dp+"realism/candidate.json"))
    check(all(candidate[k] is False for k in ("default_enabled","actual_game_route","runtime_approved","model_execution","installation_approved")),"no approval")
    candidate.update(component_id=new_id,dll_sha256=digest,experiment_commit=revision)
    dc[dp+"realism/candidate.json"]=json.dumps(candidate,indent=2).encode()
    dc[dp+"realism/README.txt"]=b"Unpublished diagnostic review: existing lease-gated readback plus passive format-rejection description. No model execution or physical device approval.\n"
    bridge=d.read(dp+"py_modules/measurement_bridge.py").decode()
    bridge=once(bridge,'live.get("admission",[])[:len(old.get("admission",[]))]==old.get("admission",[])','live.get("admission",[])[:len(old.get("admission",[]))]==old.get("admission",[]) and live.get("texture_rejections",[])[:len(old.get("texture_rejections",[]))]==old.get("texture_rejections",[])')
    dc[dp+"py_modules/measurement_bridge.py"]=bridge.encode()
    for name in ("package.json","plugin.json"):
        dc[dp+name]=manifest(d.read(dp+name),"0.3.93","0.3.94")
        lc[lp+name]=manifest(l.read(lp+name),"0.4.55","0.4.56")
    out.mkdir(parents=True,exist_ok=False)
    pack(deck,out/"DeckBild-0.3.94.zip","DeckBild",dc,{})
    pack(lab,out/"DeckBild-Lab-0.4.56.zip","DeckBild Lab",lc,{})
    # pack() verifies no unrelated files, permissions or archive paths changed.
    print("DIAGNOSTIC_PAIR",json.dumps({"host_changed":sorted(dc),"lab_changed":sorted(lc),"revision":revision,"dll_sha":digest,"published":False}),flush=True)
(out/"SHA256SUMS").write_text("".join(sha(p.read_bytes())+"  "+p.name+"\n" for p in sorted(out.glob("*.zip"))))
