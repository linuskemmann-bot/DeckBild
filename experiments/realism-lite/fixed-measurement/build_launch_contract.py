"""Launch-contract host update, identical GPU DLL and all other package contents."""
import sys,zipfile
from pathlib import Path
from build_fixed_pair import pack,check,sha,manifest
base,out=map(Path,sys.argv[1:])
check(sha(base.read_bytes())=="f425365235893d1ead1ab0d46a733f597e4920eb00eabe945a39a490965acbed","base")
out.mkdir(parents=True,exist_ok=False)
root="DeckBild/";here=Path(__file__).resolve().parent
with zipfile.ZipFile(base) as old:
    main=old.read(root+"main.py").decode()
    before='launch = "DECKBILD_REALISM_INSPECT=1 " + launch'
    check(main.count(before)==1 and "DECKBILD_REALISM_SUBMIT_OBSERVE" not in main,"expected published launch defect")
    main=main.replace(before,'launch = "DECKBILD_REALISM_INSPECT=1 DECKBILD_REALISM_SUBMIT_OBSERVE=1 " + launch')
    policy=old.read(root+"py_modules/realism_profile_policy.py").decode()
    before='FLAGS=("DECKBILD_REALISM_INSPECT",'
    check(policy.count(before)==1,"policy flag list")
    policy=policy.replace(before,'FLAGS=("DECKBILD_REALISM_INSPECT","DECKBILD_REALISM_SUBMIT_OBSERVE",')
    changes={root+"main.py":main.encode(),root+"py_modules/realism_profile_policy.py":policy.encode(),
             root+"py_modules/measurement_bridge.py":(here/"measurement_bridge_checkpoint.py").read_bytes()}
    for n in ("package.json","plugin.json"):
        changes[root+n]=manifest(old.read(root+n),"0.3.86","0.3.87")
dest=out/"DeckBild-0.3.87.zip"
pack(base,dest,"DeckBild",changes,{})
with zipfile.ZipFile(dest) as z:
    check(sha(z.read(root+"realism/OptiScaler.dll"))=="5ce90e5a1451e65eb3cbb165cf921d90e0e03b6a560255b3819303c2fc20a372","unchanged GPU DLL")
(out/"SHA256SUMS").write_text(sha(dest.read_bytes())+"  "+dest.name+"\n")
