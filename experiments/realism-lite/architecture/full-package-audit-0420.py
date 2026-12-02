"""Exact package audit. No Steam user, external app or game installation."""
import ast,hashlib,json,re,shutil,stat,sys,zipfile
from pathlib import Path,PurePosixPath
base,deck,lab,out=map(Path,sys.argv[1:5])
expected_deck=sys.argv[5] if len(sys.argv)==6 else '0.3.71'
assert re.fullmatch(r'0\.3\.\d+',expected_deck)
out.mkdir(exist_ok=False,parents=True)
def digest(b):return hashlib.sha256(b).hexdigest()
def entries(z,root):
    names={}
    for i in z.infolist():
        p=PurePosixPath(i.filename)
        assert not p.is_absolute() and ".." not in p.parts and "\\" not in i.filename and p.parts[0]==root
        assert not stat.S_ISLNK(i.external_attr>>16)
        if i.is_dir():continue
        assert i.filename not in names
        names[i.filename]=i
    assert z.testzip() is None
    return names
def extract(z,names,dest):
    for name,i in names.items():
        p=dest/name;p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(z.read(i));p.chmod((i.external_attr>>16)&0o777 or 0o644)
def methods(raw):
    tree=ast.parse(raw.decode("utf-8-sig"))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="Plugin")
    return {n.name for n in cls.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
def rpc(raw):return set(re.findall(r'\brpc\.([a-z][a-z0-9_]*)\s*\(',raw.decode("utf-8-sig")))
with zipfile.ZipFile(base) as old,zipfile.ZipFile(deck) as new,zipfile.ZipFile(lab) as labz:
    o=entries(old,"DeckBild");n=entries(new,"DeckBild");l=entries(labz,"DeckBild Lab")
    assert set(o)<=set(n),"original files removed"
    changed={k for k in o if digest(old.read(k))!=digest(new.read(k))}
    allowed={"DeckBild/main.py","DeckBild/dist/index.js","DeckBild/py_modules/deckyscaler/domain/library.py","DeckBild/py_modules/deckyscaler/application/patcher.py","DeckBild/package.json","DeckBild/plugin.json"}
    assert changed<=allowed,changed-allowed
    for name,oi in o.items():
        before=(oi.external_attr>>16)&0o777 or 0o644
        after=(n[name].external_attr>>16)&0o777 or 0o644
        assert before==after,("permission regression",name,oct(before),oct(after))
    oldrpc=rpc(old.read("DeckBild/dist/index.js"));newrpc=rpc(new.read("DeckBild/dist/index.js"))
    oldmethods=methods(old.read("DeckBild/main.py"));newmethods=methods(new.read("DeckBild/main.py"))
    assert oldmethods<=newmethods
    assert oldrpc<=newrpc and newrpc-oldrpc=={"realism_apply"}
    assert newrpc<=newmethods,newrpc-newmethods
    assert json.loads(new.read("DeckBild/package.json"))["version"]==expected_deck
    assert json.loads(labz.read("DeckBild Lab/package.json"))["version"]=="0.4.20"
    assert labz.read("DeckBild Lab/COMMIT.txt").decode().strip()=="09f8c87d2148aed68390ee842490d3b391b7fff6"
    lm=methods(labz.read("DeckBild Lab/main.py"))
    required={"status","set_recording","start_measurement","start_realism_benchmark","stop_realism_benchmark","export_realism_benchmark","set_image_analysis","inspect_adapter_game","manage_adapter_game","optiscaler_adapter","plan_adapter_launch","start_device_login","cancel_device_login","sync_now","disable_upload","configure_upload","export_reports"}
    assert required<=lm
    labjs=labz.read("DeckBild Lab/dist/index.js").decode("utf-8-sig")
    assert all(re.search(r'["\x27]'+name+r'["\x27]',labjs) for name in required),[name for name in required if not re.search(r'["\x27]'+name+r'["\x27]',labjs)]
    assert (l["DeckBild Lab/realism-benchmark/factorial-bench"].external_attr>>16)&0o100
    assert "DeckBild Lab/worker_lifecycle.py" in l
    extract(new,n,out/"deck");extract(labz,l,out/"lab")
    report={"original_files":len(o),"candidate_files":len(n),"unchanged_original_files":len(o)-len(changed),"changed_original_files":sorted(changed),"executable_original_files":sum(bool((i.external_attr>>16)&0o111) for i in o.values()),"original_rpc_calls":sorted(oldrpc),"candidate_rpc_calls":sorted(newrpc),"lab_required_rpc":sorted(required),"lab_backend_methods":len(lm),"deck_version":expected_deck,"lab_version":"0.4.20","actual_device_tested":False,"release_approved":False}
shutil.copyfile(deck,out/"deck-candidate.zip")
(out/"audit.json").write_text(json.dumps(report,indent=2)+"\n")
print("full_package_integrity_and_rpc_links=passed",json.dumps(report,sort_keys=True))
