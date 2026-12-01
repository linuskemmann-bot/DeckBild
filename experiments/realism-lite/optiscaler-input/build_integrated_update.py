"""Fold the tested Realism preview into the existing Upscaling controls.
The normal profile transaction remains the only apply action.
"""
import argparse,hashlib,json,pathlib,zipfile
VERSION="0.3.65"
BASE_SHA="ec4b222f8d740020124b26780c270011b36b75301af3149a1aced5beb75bc5bb"
DLL_SHA="be34063638305b32d051d6e5f65f4e9329ac8cce3de1dc4358f1b2a64c1d86f8"
START='    note("REALISM · Experimentelle Grafikverbesserung", "info"),'
END='    id === "292030" && String(profile.opti_version || "").startsWith("telemetry-") &&'
HELPERS='''function realismSaved(profile) {
  return String(profile?.opti_version || "").startsWith("realism-");
}
function realismDraft(profile, draft) {
  return profile?.phase !== "reset" && (typeof draft?.realism === "boolean" ? draft.realism : realismSaved(profile));
}
function realismCompatible(id, scale, fg) {
  return id === "292030" && ["auto","fsr2","fsr3","fsr4","xess"].includes(scale) && fg === "off";
}
function realismApplyBlocked(reset, enabled, id, scale, fg) {
  return !reset && enabled && !realismCompatible(id, scale, fg);
}
function realismControl(enabled, change, disabled) {
  // Native Decky focusable switch. Older frontend libraries can use the
  // existing DeckBild button, with immediate state change and no modal.
  return DFL.ToggleField
    ? h(DFL.ToggleField, {label:"Realism (experimentell)", checked:enabled, onChange:change, disabled})
    : button("Realism: " + (enabled ? "Ein" : "Aus"), () => change(!enabled), disabled, "component", "scale");
}
'''
CARD='''        h("div", { className: "dbx-realism" },
          realismControl(realism, choose("realism"), !!busy || !ready || !!resetRequired || (!realism && id !== "292030")),
          id !== "292030"
            ? note("Experimenteller Test zunächst nur für The Witcher 3.", "info")
            : realism && !realismCompatible(id, scale, fg)
              ? note("Realism: Auto, FSR 2/3/4 oder XeSS wählen und Frame Generation ausschalten; alternativ Realism ausschalten.", "warn")
              : realism
                ? note("DX12 · HDR und externe Frame Generation aus. HUD-Farben können sich ändern. Anwenden bestätigt diese Testbedingungen.", "warn")
                : null,
          realism && realismSaved(profile) && note("Testprofil eingerichtet · tatsächliche GPU-Aktivität nicht bestätigt.", "info"),
        ),
'''
def replace_once(s,a,b):
    if s.count(a)!=1:raise ValueError("unexpected UI anchor "+repr(a[:120]))
    return s.replace(a,b,1)
def frontend(js):
    if js.count(START)!=1 or js.count(END)!=1:raise ValueError("unexpected previous menu")
    start=js.index(START);end=js.index(END,start)
    if "Realism-Test aktivieren" not in js[start:end]:raise ValueError("old button missing")
    js=js[:start]+js[end:]
    js=replace_once(js,'function readDraft(id) {',HELPERS+'function readDraft(id) {')
    js=replace_once(js,'  const [fg, setFg] = R.useState("off");','  const [fg, setFg] = R.useState("off");\n  const [realism, setRealism] = R.useState(false);')
    js=replace_once(js,'    setFg(resetting ? "off" : draft?.fg || p.fg || "off");','    setFg(resetting ? "off" : draft?.fg || p.fg || "off");\n    setRealism(realismDraft(p, draft));')
    js=replace_once(js,'    setReady(false);\n    setProfile({});','    setReady(false);\n    setProfile({});\n    setRealism(false);')
    js=replace_once(js,'  const dirty = ready && (scale !== (profile.scale || "stock") || fg !== (profile.fg || "off"));','  const dirty = ready && (scale !== (profile.scale || "stock") || fg !== (profile.fg || "off") || realism !== realismSaved(profile));')
    js=replace_once(js,'const next = { ...(readDraft(id) || { scale, fg }), [field]: value };','const next = { scale, fg, realism, ...(readDraft(id) || {}), [field]: value };')
    js=replace_once(js,'    setScale(next.scale);\n    setFg(next.fg);','    setScale(next.scale);\n    setFg(next.fg);\n    setRealism(next.realism === true);')
    js=replace_once(js,'          "Upscaling",\n          scaleOptions,','          "Upscaling & Bildqualität",\n          scaleOptions,')
    anchor='          choose("scale"),\n          !!busy || !ready || resetRequired,\n          "scale",\n        ),'
    js=replace_once(js,anchor,anchor+'\n'+CARD.rstrip())
    js=replace_once(js,'() => changeProfile(resetChoice)),','() => changeProfile(resetChoice, !resetChoice && realism ? "realism" : false)),')
    js=replace_once(js,'!!busy || !ready || !gameStopped || (scale === "stock" && fg === "off" && !profile.phase),',
       '!!busy || !ready || !gameStopped || (scale === "stock" && fg === "off" && !profile.phase) || realismApplyBlocked(resetChoice, realism, id, scale, fg),')
    js=replace_once(js,'  async function changeProfile(reset, telemetry = false) {','''  async function changeProfile(reset, telemetry = false) {
    if (!reset && telemetry === "realism" && !realismCompatible(id, scale, fg))
      throw Error("Realism-Testprofil nicht kompatibel. Bitte Auswahl korrigieren.");''')
    return js
def digest(path):
    with open(path,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def build(source,out):
    if digest(source)!=BASE_SHA:raise ValueError("unexpected base ZIP")
    out.mkdir(parents=True,exist_ok=False)
    target=out/("DeckBild-"+VERSION+".zip")
    changed=set()
    with zipfile.ZipFile(source) as src,zipfile.ZipFile(target,"w",zipfile.ZIP_DEFLATED) as dst:
        if len(set(src.namelist()))!=len(src.namelist()):raise ValueError("duplicate paths")
        for item in src.infolist():
            data=src.read(item)
            if item.filename=="DeckBild/dist/index.js":
                data=frontend(data.decode("utf-8-sig")).encode();changed.add(item.filename)
            elif item.filename in ("DeckBild/package.json","DeckBild/plugin.json"):
                p=json.loads(data)
                if "version" in p:
                    if p["version"]!="0.3.64":raise ValueError("wrong version")
                    p["version"]=VERSION;data=(json.dumps(p,indent=2)+"\n").encode();changed.add(item.filename)
            dst.writestr(item,data)
    with zipfile.ZipFile(source) as src,zipfile.ZipFile(target) as dst:
        assert dst.testzip() is None and src.namelist()==dst.namelist()
        assert {n for n in src.namelist() if src.read(n)!=dst.read(n)}==changed
        assert {"DeckBild/package.json","DeckBild/dist/index.js"}.issubset(changed)
        assert hashlib.sha256(dst.read("DeckBild/realism/OptiScaler.dll")).hexdigest()==DLL_SHA
        dst.extractall(out/"fixture")
        (out/"realism-ui-fixture.cjs").write_text(HELPERS+"\nmodule.exports={realismSaved,realismDraft,realismCompatible,realismApplyBlocked,realismControl};\n")
    (out/"SHA256SUMS").write_text(digest(target)+"  "+target.name+"\n")
    print("integrated_realism_package_sha256="+digest(target))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("source",type=pathlib.Path);p.add_argument("out",type=pathlib.Path)
    a=p.parse_args();build(a.source,a.out)
