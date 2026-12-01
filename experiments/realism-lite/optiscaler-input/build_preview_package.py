"""Build a CI-only DeckBild Realism preview from exact tested release and host."""
import argparse,ast,hashlib,json,shutil,stat,sys,zipfile
from pathlib import Path
from deckbild_candidate import validate,digest
from instrument_current import instrument,replace_once
HERE=Path(__file__).resolve().parent
BASE_SHA="9bbc39113f45d908ba4c407d2493bf289603050c1f295db4ff8ddbb34cb0fe1f"
HOST_COMMIT="3d2b7737b67f7c63d6f212dd1199c5d9d4cfb14e"
MANIFEST_SHA="70478372f5e928945148443df79821a1af4c3ace16a5f0ddb398ba3dc561eabf"
RUN_ID="46610265909"
DLL_SHA="be34063638305b32d051d6e5f65f4e9329ac8cce3de1dc4358f1b2a64c1d86f8"

def frontend(js,scales):
    js=replace_once(js,'    "telemetry_apply",\n','    "telemetry_apply",\n    "realism_apply",\n')
    js=replace_once(js,'  async function changeProfile(reset, telemetry = false) {',
        '  async function changeProfile(reset, telemetry = false) {')
    old='const p = reset ? await rpc.reset(id, current) : telemetry ? await rpc.telemetry_apply(id, scale, fg, current, true) : await rpc.apply(id, scale, fg, current);'
    new='const p = reset ? await rpc.reset(id, current) : telemetry === "realism" ? await rpc.realism_apply(id, scale, fg, current, true, true, true, true) : telemetry ? await rpc.telemetry_apply(id, scale, fg, current, true) : await rpc.apply(id, scale, fg, current);'
    js=replace_once(js,old,new)
    anchor='    id === "292030" && String(profile.opti_version || "").startsWith("telemetry-") &&'
    visible=json.dumps(sorted(scales),ensure_ascii=True)
    extra='''    id === "292030" && String(profile.opti_version || "").startsWith("realism-") &&
      note("Realism-Testprofil eingerichtet (nicht gleichbedeutend mit aktiver GPU-Ausgabe). Normales Anwenden stellt die reguläre Bibliothek wieder her.", "warn"),
    id === "292030" && !String(profile.opti_version || "").startsWith("realism-") &&
      note("Realism-Vorschau: nur DX12, SDR und Frame Generation aus (auch extern). HUD-Farben können sich ändern. Mit dem Testknopf bestätigst du diese Voraussetzungen.", "info"),
    id === "292030" && '''+visible+'''.includes(scale) && fg === "off" && !resetRequired && button(
      String(profile.opti_version || "").startsWith("realism-") ? "Realism ausschalten" : "Realism-SDR-Test aktivieren",
      () => action("Ändere Realism-Testprofil …", () => changeProfile(false, String(profile.opti_version || "").startsWith("realism-") ? false : "realism")),
      !!busy || !ready || !gameStopped || !!missing,
      "primary",
      "component",
    ),
'''
    return replace_once(js,anchor,extra+anchor)

def build(base,candidate,fixture,out):
    base=base.resolve();candidate=candidate.resolve();fixture=fixture.resolve();out=out.resolve()
    if digest(base,256*1024*1024)!=BASE_SHA:raise ValueError("base hash")
    result=validate(candidate,MANIFEST_SHA,HOST_COMMIT)
    if result["dll_sha256"]!=DLL_SHA:raise ValueError("candidate mismatch")
    out.mkdir(parents=True,exist_ok=False)
    root=out/"DeckBild"
    with zipfile.ZipFile(base) as z:
        names=set();total=0
        for info in z.infolist():
            p=Path(info.filename)
            if info.filename in names or p.is_absolute() or ".." in p.parts or not p.parts or p.parts[0]!="DeckBild" or stat.S_ISLNK(info.external_attr>>16):
                raise ValueError("unsafe archive entry")
            names.add(info.filename);total+=info.file_size
            if len(names)>20000 or total>1024*1024*1024:raise ValueError("archive limit")
            if info.is_dir():continue
            f=out/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(z.read(info))
            # ZIP reconstruction must preserve the original safe Unix permission bits.
            f.chmod((info.external_attr>>16)&0o777 or 0o644)
    modules=root/"py_modules"
    support=(fixture/"support-manifest.json").read_bytes()
    if not support or len(support)>1024*1024:raise ValueError("missing support manifest")
    pin=f'ID={result["id"]!r}\nDLL_SHA={DLL_SHA!r}\nORIGIN={"https://github.com/linuskemmann-bot/DeckBild/actions/runs/"+RUN_ID!r}\nSUPPORT_SHA={hashlib.sha256(support).hexdigest()!r}\n'
    (modules/"realism_pin.py").write_text(pin)
    # Reuse the already-tested source transforms, injecting the exact pin only
    # in this build process (never clobber the bundled telemetry modules).
    import types
    pinmod=types.ModuleType("candidate_pin")
    exec(pin,pinmod.__dict__)
    sys.modules["candidate_pin"]=pinmod
    from activate_component import apply
    apply(modules)
    # Existing telemetry install_component.py stays byte-for-byte unchanged.
    code=(HERE/"install_component.py").read_text().replace("from candidate_pin import","from realism_pin import")
    (modules/"realism_install_component.py").write_text(code)
    shutil.copyfile(HERE/"realism_install.py",modules/"realism_install.py")
    shutil.copyfile(HERE/"profile_policy.py",modules/"realism_profile_policy.py")
    main=root/"main.py";src=main.read_text(encoding="utf-8-sig")
    scales=None
    for node in ast.parse(src).body:
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="SCALE" for t in node.targets):
            scales=ast.literal_eval(node.value)
    if not isinstance(scales,dict) or not scales or "stock" in scales:raise ValueError("unexpected scale contract")
    main.write_text(instrument(src),encoding="utf-8")
    js=root/"dist/index.js";js.write_text(frontend(js.read_text(encoding="utf-8-sig"),scales),encoding="utf-8")
    payload=root/"realism";payload.mkdir()
    for name in ("OptiScaler.dll","LICENSE","candidate.json"):
        shutil.copyfile(candidate/name,payload/name)
    (payload/"support-manifest.json").write_bytes(support)
    (payload/"README.txt").write_text("CI-only Realism experiment. Not a stable update. Witcher 3 DX12 SDR, no frame generation, OptiScaler-managed upscalers only; possible HUD color changes. Use ordinary Apply to return to standard. Corresponding source accompanies this test package.\n")
    for p in root.rglob("*.py"):ast.parse(p.read_text(encoding="utf-8-sig"))
    # Intentionally retain the original plugin identity/version for CI review;
    # never advertise this archive through stable self-update.
    data=json.loads((root/"package.json").read_text())
    if data["version"]!="0.3.62":raise ValueError("wrong base version")
    archive=out/"DeckBild-0.3.62-realism-preview-CI.zip"
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for p in sorted(root.rglob("*")):
            if p.is_file():z.write(p,p.relative_to(out).as_posix())
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:raise ValueError("archive CRC")
    with zipfile.ZipFile(base) as before,zipfile.ZipFile(archive) as after:
        changed={n for n in before.namelist() if not n.endswith("/") and before.read(n)!=after.read(n)}
        expected={"DeckBild/main.py","DeckBild/dist/index.js","DeckBild/py_modules/deckyscaler/domain/library.py","DeckBild/py_modules/deckyscaler/application/patcher.py"}
        if changed!=expected:raise ValueError("unexpected changed files: "+repr(changed))
    shutil.copyfile(candidate/"OptiScaler-corresponding-source.zip",out/"OptiScaler-corresponding-source.zip")
    shutil.copyfile(candidate/"LICENSE",out/"OptiScaler-LICENSE.txt")
    print("realism_preview_package_built="+digest(archive,512*1024*1024))
    print("eligible_scalers="+",".join(sorted(scales)))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("base","candidate","fixture","output"):p.add_argument(n,type=Path)
    a=p.parse_args();build(a.base,a.candidate,a.fixture,a.output)
