"""Read-only deployment audit of the exact unpublished plugin archive.
Unlike the transition fixture, inspect real packaged installer and runtime code.
No installation, no network access, no private config, no release authorization.
"""
import ast,hashlib,json,re,sys,zipfile
from pathlib import Path
from build_fixed_pair import entries
root=Path(sys.argv[1])
def digest(data):return hashlib.sha256(data).hexdigest()
def one(z,name):
    names=[n for n in z.namelist() if n.endswith("/"+name) and "/tests/" not in n]
    assert len(names)==1,(name,names)
    return names[0],z.read(names[0]).decode("utf-8-sig")
def block(s,node):return ast.get_source_segment(s,node)
def relevant(s,pat):
    return [{"line":i,"text":v.strip()[:400]} for i,v in enumerate(s.splitlines(),1) if re.search(pat,v,re.I)][:100]
with zipfile.ZipFile(root/"DeckBild-0.3.93.zip") as z:
    files=entries(z,"DeckBild")
    p="DeckBild/"
    manifest=json.loads(z.read(p+"package.json"))
    assert manifest["version"]=="0.3.93"
    pin=ast.parse(z.read(p+"py_modules/live_identity_pin.py").decode())
    constants={n.targets[0].id:ast.literal_eval(n.value) for n in pin.body if isinstance(n,ast.Assign)}
    dll=z.read(p+"realism/OptiScaler.dll")
    assert constants["BUILD_REVISION"]=="163d06ecba04ce2ab8a5d5bd757f08815f4aa35f"
    assert digest(dll)==constants["DLL_SHA256"]
    candidate=json.loads(z.read(p+"realism/candidate.json"))
    assert candidate["dll_sha256"]==digest(dll)
    for k in ("default_enabled","actual_game_route","runtime_approved","model_execution","installation_approved"):assert candidate[k] is False
    print("PACKAGE_NATIVE_PIN",json.dumps(constants),flush=True)
    print("PACKAGED_NATIVE_FILES",json.dumps([{"name":n,"size":files[n].file_size,"sha256":digest(z.read(n))} for n in files if n.lower().endswith((".dll",".exe",".7z"))]),flush=True)
    # Exact shipped code, not the mock installer. Bounded static evidence for
    # dependency provenance, runtime discovery, and the startup-only gate.
    print("PACKAGE_SUPPORT_MANIFESTS",json.dumps([{"name":n,"size":files[n].file_size,"sha256":digest(z.read(n))} for n in files if n.startswith(p+"realism/") and n.endswith(".json")]),flush=True)
    support=z.read(p+"realism/support-manifest.json")
    pin_source=z.read(p+"py_modules/realism_pin.py").decode("utf-8-sig")
    pin_tree=ast.parse(pin_source)
    support_sha=next(ast.literal_eval(n.value) for n in pin_tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="SUPPORT_SHA" for t in n.targets))
    assert digest(support)==support_sha
    print("VERIFIED_SUPPORT_MANIFEST",json.dumps(json.loads(support)),flush=True)
    print("RUNTIME_MODULE_LOCATORS",json.dumps([n for n in files if "runtime" in n.lower() and n.endswith(".py") and "/tests/" not in n]),flush=True)
    for name_key in ("py_modules/realism_install.py","py_modules/realism_install_component.py","deckyscaler/application/library.py","deckyscaler/domain/library.py","deckyscaler/application/patcher.py","py_modules/deckbild_runtime.py"):
        basename=name_key.rsplit("/",1)[-1]
        try:name,s=one(z,name_key)
        except AssertionError as e:
            print("SOURCE_LOOKUP_UNRESOLVED",str(e),flush=True)
            raise
        tree=ast.parse(s)
        print("PACKAGED_SOURCE",name,"sha256",digest(s.encode()),flush=True)
        if basename in ("realism_install.py","realism_install_component.py"):print(s,flush=True)
        for node in ast.walk(tree):
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and (
                (basename=="realism_install.py" and re.search(r"ensure|install|source|download|verif|extract|asset",node.name,re.I)) or
                (basename=="library.py" and re.search(r"install|download|fetch|asset|file|release",node.name,re.I)) or
                (basename=="deckbild_runtime.py" and node.name in ("processes","snapshot","matches_app","owned_proxy","start_ticks","mapped_pids"))):
                print("FUNCTION",node.name,"lines",node.lineno,node.end_lineno,flush=True)
                src=block(s,node)
                if src and len(src)<=6500:print(src,flush=True)
        print("DEPLOYMENT_REFERENCES",json.dumps(relevant(s,r"fidelityfx|optiscaler|https://|sha256|source_id|enableffxinputs|useffxinputs|enablehotswapping|SteamAppId|STEAM_COMPAT|/proc/")),flush=True)
    print("PASS exact package identity, disabled execution gates, installer/runtime source audit; dependency installation NOT exercised",flush=True)
print("RUNTIME_APPROVED=false; no device access; no private report transfer")
