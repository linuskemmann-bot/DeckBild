"""Build a separate, explicitly experimental DeckBild package from the pinned release.
The companion corresponding-source ZIP and GPL license are separate CI deliverables.
No stable release is changed.
"""
import argparse,ast,hashlib,json,shutil,stat,zipfile
from pathlib import Path
from activate_component import apply as apply_overlay,replace_once
from instrument_selection import instrument,EXPECTED
from activate_component import DLL_SHA,ID

HERE=Path(__file__).resolve().parent
VERSION="0.3.58"

def frontend(js):
    js=replace_once(js,'    "apply",\n','    "apply",\n    "telemetry_apply",\n')
    js=replace_once(js,'  async function changeProfile(reset) {','  async function changeProfile(reset, telemetry = false) {')
    js=replace_once(js,'const p = reset ? await rpc.reset(id, current) : await rpc.apply(id, scale, fg, current);',
        'const p = reset ? await rpc.reset(id, current) : telemetry ? await rpc.telemetry_apply(id, scale, fg, current, true) : await rpc.apply(id, scale, fg, current);')
    js=replace_once(js,'    feedback(statusHint, pending ?',
        '''    id === "292030" && scale === "fsr4" && ["off", "xe"].includes(fg) && !resetRequired && button(
      "Grafikdaten-Test anwenden",
      () => action("Richte OptiScaler-Test ein …", () => changeProfile(false, true)),
      !!busy || !ready || !gameStopped || !!missing,
      "primary",
      "component",
    ),
    id === "292030" && String(profile.opti_version || "").startsWith("telemetry-") &&
      note("OptiScaler-Testprofil aktiv. In Lab Grafikdaten aktivieren. Normales Anwenden stellt die reguläre Bibliothek wieder her.", "warn"),
    feedback(statusHint, pending ?''')
    return js

def build(base,fixture,out):
    base=Path(base);fixture=Path(fixture);out=Path(out)
    if hashlib.sha256(base.read_bytes()).hexdigest()!=EXPECTED:raise ValueError("base hash")
    out.mkdir(parents=True,exist_ok=False)
    with zipfile.ZipFile(base) as z:
        for i in z.infolist():
            p=Path(i.filename)
            if p.is_absolute() or ".." in p.parts or p.parts[0]!="DeckBild" or stat.S_ISLNK(i.external_attr>>16):
                raise ValueError("unsafe entry")
            if i.is_dir():continue
            f=out/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(z.read(i))
    root=out/"DeckBild"
    apply_overlay(root/"py_modules")
    main=root/"main.py"
    main.write_text(instrument(main.read_text(encoding="utf-8-sig")),encoding="utf-8")
    for name in ("deckbild_telemetry_policy.py","deckbild_telemetry_install.py","install_component.py"):
        shutil.copyfile(HERE/name,root/"py_modules"/name)
    js=root/"dist/index.js";js.write_text(frontend(js.read_text(encoding="utf-8-sig")),encoding="utf-8")
    p=root/"package.json";data=json.loads(p.read_text());data["version"]=VERSION;p.write_text(json.dumps(data,indent=2)+"\n")
    folder=root/"telemetry";folder.mkdir()
    for name in ("OptiScaler.dll","LICENSE","candidate.json"):
        shutil.copyfile(fixture/"candidate"/name,folder/name)
    shutil.copyfile(fixture/"support-manifest.json",folder/"support-manifest.json")
    if hashlib.sha256((folder/"OptiScaler.dll").read_bytes()).hexdigest()!=DLL_SHA:raise ValueError("payload hash")
    (folder/"README.txt").write_text("EXPERIMENTAL ONLY. Witcher 3 DX12, FSR 4, optional XeFG. No device test yet. GPL corresponding source: companion OptiScaler-corresponding-source.zip in the same CI build. Normal Apply restores the ordinary component. Do not distribute without source and license.\n")
    for p in root.rglob("*.py"):ast.parse(p.read_text(encoding="utf-8-sig"))
    package=out/("DeckBild-"+VERSION+"-telemetry-test.zip")
    with zipfile.ZipFile(package,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for p in sorted(root.rglob("*")):
            if p.is_file():z.write(p,p.relative_to(out).as_posix())
    with zipfile.ZipFile(package) as z:
        if z.testzip() is not None:raise ValueError("invalid package")
    shutil.copyfile(fixture/"candidate"/"OptiScaler-corresponding-source.zip",out/"OptiScaler-corresponding-source.zip")
    shutil.copyfile(fixture/"candidate"/"LICENSE",out/"OptiScaler-LICENSE.txt")
    print("Experimental plugin archive created:",package)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("base","fixture","out"):p.add_argument(name,type=Path)
    a=p.parse_args();build(a.base,a.fixture,a.out)
