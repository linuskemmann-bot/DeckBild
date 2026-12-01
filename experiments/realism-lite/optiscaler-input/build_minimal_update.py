"""Restore the original 0.3.62 UI, adding only one Realism button below FG.
Keep the already transaction-tested backend and DLL of 0.3.65.
"""
import argparse,hashlib,json,pathlib,zipfile
VERSION="0.3.66"
BASE_SHA="cecd1fbe7f67bc8b4b4b2929728a22d2a797a9fdaad12f4d4c23bf9c464cc650"
ORIGINAL_SHA="9bbc39113f45d908ba4c407d2493bf289603050c1f295db4ff8ddbb34cb0fe1f"
DLL_SHA="be34063638305b32d051d6e5f65f4e9329ac8cce3de1dc4358f1b2a64c1d86f8"
RPC_OLD='const p = reset ? await rpc.reset(id, current) : telemetry ? await rpc.telemetry_apply(id, scale, fg, current, true) : await rpc.apply(id, scale, fg, current);'
RPC_NEW='const p = reset ? await rpc.reset(id, current) : telemetry === "realism" ? await rpc.realism_apply(id, scale, fg, current, true, true, true, true) : telemetry ? await rpc.telemetry_apply(id, scale, fg, current, true) : await rpc.apply(id, scale, fg, current);'
ANCHOR='          choose("fg"),\n          !!busy || !ready || resetRequired,\n          "frames",\n        ),'
CARD='''        h("div", { className: "dbx-realism" },
          button(
            String(profile.opti_version || "").startsWith("realism-") ? "Realism ausschalten" : "Realism-Test aktivieren",
            () => action("Ändere Realism-Testprofil …", () => changeProfile(false, String(profile.opti_version || "").startsWith("realism-") ? false : "realism")),
            id !== "292030" || !["auto","fsr2","fsr3","fsr4","xess"].includes(scale) || fg !== "off" || !!resetRequired || !!busy || !ready || !gameStopped || !!missing,
            "primary",
            "component",
          ),
          id !== "292030"
            ? note("Experimentell · zunächst The Witcher 3.", "info")
            : scale === "stock"
              ? note("Spielstandard ohne Upscaler: noch nicht unterstützt.", "info")
              : !["auto","fsr2","fsr3","fsr4","xess"].includes(scale)
                ? note("Für Realism Auto, FSR 2/3/4 oder XeSS wählen.", "info")
                : fg !== "off"
                  ? note("Für Realism Frame Generation ausschalten.", "info")
                  : String(profile.opti_version || "").startsWith("realism-")
                    ? note("Testprofil eingerichtet · GPU-Aktivität nicht bestätigt. Normales Anwenden stellt das reguläre Profil wieder her.", "info")
                    : note("DX12 · HDR und externe FG aus. HUD-Farben können sich ändern. Der Testknopf bestätigt diese Bedingungen.", "info"),
        ),
'''
def replace_once(s,a,b):
    if s.count(a)!=1:raise ValueError("unexpected UI anchor "+repr(a[:120]))
    return s.replace(a,b,1)
def frontend(original):
    js=replace_once(original,'    "telemetry_apply",\n','    "telemetry_apply",\n    "realism_apply",\n')
    js=replace_once(js,RPC_OLD,RPC_NEW)
    js=replace_once(js,ANCHOR,ANCHOR+"\n"+CARD.rstrip())
    # Remove precisely our three additions and recover the original UI exactly.
    reversed_js=js.replace("\n"+CARD.rstrip(),"",1).replace(RPC_NEW,RPC_OLD,1).replace('    "realism_apply",\n',"",1)
    if reversed_js!=original:raise AssertionError("unrelated UI modification")
    return js
def digest(path):
    with open(path,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def build(source,original,out):
    if digest(source)!=BASE_SHA or digest(original)!=ORIGINAL_SHA:raise ValueError("unexpected input")
    out.mkdir(parents=True,exist_ok=False)
    target=out/("DeckBild-"+VERSION+".zip")
    changed=set()
    with zipfile.ZipFile(original) as old:
        original_ui=old.read("DeckBild/dist/index.js").decode("utf-8-sig")
    with zipfile.ZipFile(source) as src,zipfile.ZipFile(target,"w",zipfile.ZIP_DEFLATED) as dst:
        if len(set(src.namelist()))!=len(src.namelist()):raise ValueError("duplicate paths")
        for item in src.infolist():
            data=src.read(item)
            if item.filename=="DeckBild/dist/index.js":
                data=frontend(original_ui).encode();changed.add(item.filename)
            elif item.filename in ("DeckBild/package.json","DeckBild/plugin.json"):
                p=json.loads(data)
                if "version" in p:
                    if p["version"]!="0.3.65":raise ValueError("wrong version")
                    p["version"]=VERSION;data=(json.dumps(p,indent=2)+"\n").encode();changed.add(item.filename)
            dst.writestr(item,data)
    with zipfile.ZipFile(source) as src,zipfile.ZipFile(target) as dst:
        assert dst.testzip() is None and src.namelist()==dst.namelist()
        assert {n for n in src.namelist() if src.read(n)!=dst.read(n)}==changed
        assert {"DeckBild/package.json","DeckBild/dist/index.js"}.issubset(changed)
        assert hashlib.sha256(dst.read("DeckBild/realism/OptiScaler.dll")).hexdigest()==DLL_SHA
        dst.extractall(out/"fixture")
        (out/"realism-button-fixture.cjs").write_text("module.exports = ({id,profile,scale,fg,resetRequired,busy,ready,gameStopped,missing,h,note,button,action,changeProfile}) => [\n"+CARD+"];\n")
    (out/"SHA256SUMS").write_text(digest(target)+"  "+target.name+"\n")
    print("original_ui_restored_except_realism_button_and_rpc=1")
    print("minimal_realism_package_sha256="+digest(target))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("source","original","out"):p.add_argument(name,type=pathlib.Path)
    a=p.parse_args();build(a.source,a.original,a.out)
