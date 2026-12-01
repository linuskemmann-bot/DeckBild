"""Expose the opt-in Realism preview in a normal DeckBild update.
Repackage only the published, transaction-tested preview; exclude native WIP.
"""
import argparse,hashlib,json,pathlib,zipfile
VERSION="0.3.64"
PREVIEW_SHA="8636734496998bd1c957e7bc3db3215d1fc88c7bf20602f7c0f759ab14543872"
DLL_SHA="be34063638305b32d051d6e5f65f4e9329ac8cce3de1dc4358f1b2a64c1d86f8"
START='    id === "292030" && String(profile.opti_version || "").startsWith("realism-") &&'
END='    id === "292030" && String(profile.opti_version || "").startsWith("telemetry-") &&'
# The entry is always rendered on the primary profile page, not hidden by FG,
# scale, selected game or reset state. Only the action is gated. Active profiles
# may use the ordinary Apply/Reset recovery route even if selections changed.
CARD='''    note("REALISM · Experimentelle Grafikverbesserung", "info"),
    id !== "292030" && note("Für den ersten Test The Witcher 3 auswählen. Weitere Spiele sind noch nicht freigegeben.", "info"),
    id === "292030" && String(profile.opti_version || "").startsWith("realism-") &&
      note("Realism-Testprofil eingerichtet. Tatsächliche GPU-Aktivität noch nicht bestätigt. Zum Ausschalten normales Profil anwenden.", "warn"),
    id === "292030" && !String(profile.opti_version || "").startsWith("realism-") &&
      note("DX12 und SDR im Spiel einstellen, Frame Generation intern und extern ausschalten. HUD-Farben können sich ändern. Der Testknopf bestätigt diese Voraussetzungen.", "info"),
    id === "292030" && !["auto","fsr2","fsr3","fsr4","xess"].includes(scale) &&
      note("Für die Vorschau Auto, FSR 2/3/4 oder XeSS wählen. Spielstandard und HelixSR sind noch nicht freigegeben.", "warn"),
    id === "292030" && fg !== "off" &&
      note("Für den Realism-Test oben Frame Generation auf Aus stellen.", "warn"),
    button(
      String(profile.opti_version || "").startsWith("realism-") ? "Realism ausschalten" : "Realism-Test aktivieren",
      () => action("Ändere Realism-Testprofil …", () => changeProfile(false, String(profile.opti_version || "").startsWith("realism-") ? false : "realism")),
      id !== "292030" || !["auto","fsr2","fsr3","fsr4","xess"].includes(scale) || fg !== "off" || !!resetRequired || !!busy || !ready || !gameStopped || !!missing,
      "primary",
      "component",
    ),
'''
def frontend(js):
    if js.count(START)!=1 or js.count(END)!=1:raise ValueError("unexpected published menu")
    start=js.index(START);end=js.index(END,start)
    old=js[start:end]
    if "Realism-SDR-Test aktivieren" not in old or "changeProfile(false," not in old:raise ValueError("unexpected preview controls")
    # Keep it on the primary screen directly beside normal profile controls.
    return js[:start]+CARD+js[end:]
def digest(path):
    with open(path,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def build(source,out):
    if digest(source)!=PREVIEW_SHA:raise ValueError("unexpected prerelease")
    out.mkdir(parents=True,exist_ok=False)
    dest=out/("DeckBild-"+VERSION+".zip")
    changed=set()
    with zipfile.ZipFile(source) as src,zipfile.ZipFile(dest,"w",zipfile.ZIP_DEFLATED) as dst:
        if len(set(src.namelist()))!=len(src.namelist()):raise ValueError("duplicate paths")
        for item in src.infolist():
            data=src.read(item)
            if item.filename=="DeckBild/dist/index.js":
                data=frontend(data.decode("utf-8-sig")).encode();changed.add(item.filename)
            elif item.filename in ("DeckBild/package.json","DeckBild/plugin.json"):
                p=json.loads(data)
                if "version" in p:
                    if p["version"]!="0.3.63-realism.1":raise ValueError("unexpected version")
                    p["version"]=VERSION;data=(json.dumps(p,indent=2)+"\n").encode();changed.add(item.filename)
            dst.writestr(item,data)
    with zipfile.ZipFile(source) as src,zipfile.ZipFile(dest) as dst:
        assert dst.testzip() is None and src.namelist()==dst.namelist()
        assert {n for n in src.namelist() if src.read(n)!=dst.read(n)}==changed
        assert {"DeckBild/package.json","DeckBild/dist/index.js"}.issubset(changed)
        assert hashlib.sha256(dst.read("DeckBild/realism/OptiScaler.dll")).hexdigest()==DLL_SHA
        dst.extractall(out/"fixture")
        (out/"menu-fixture.js").write_text("module.exports = ("+
            "({id,profile,scale,fg,resetRequired,busy,ready,gameStopped,missing,note,button,action,changeProfile}) => [\n"+CARD+"]);\n")
    (out/"SHA256SUMS").write_text(digest(dest)+"  "+dest.name+"\n")
    print("optional_realism_update_sha256="+digest(dest))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=pathlib.Path);p.add_argument("out",type=pathlib.Path)
    a=p.parse_args();build(a.source,a.out)
