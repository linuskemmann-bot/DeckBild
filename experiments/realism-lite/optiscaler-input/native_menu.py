"""CI-only native Realism control on the original DeckBild menu.
Do not enable it in the published 0.3.66 package or with an old host.
"""
from pathlib import Path
import sys
from build_minimal_update import frontend as minimal_frontend, CARD, replace_once

NATIVE_CARD = '''        h("div", { className: "dbx-realism" },
          button(
            String(profile.opti_version || "").startsWith("realism-") ? "Realism ausschalten" : "Realism-Test aktivieren",
            () => action("Ändere Realism-Testprofil …", () =>
              String(profile.opti_version || "").startsWith("realism-")
                ? changeProfile(scale === "stock" && fg === "off", false)
                : changeProfile(false, "realism")),
            !!resetRequired || !!busy || !ready || !gameStopped ||
              (String(profile.opti_version || "").startsWith("realism-")
                ? false
                : id !== "292030" || !["stock","auto","fsr2","fsr3","fsr4","xess"].includes(scale) || fg !== "off" || (scale !== "stock" && !!missing)),
            "primary",
            "component",
          ),
          id !== "292030"
            ? note("Experimentell · zunächst The Witcher 3.", "info")
            : String(profile.opti_version || "").startsWith("realism-")
              ? note("Testprofil eingerichtet · GPU-Aktivität nicht bestätigt. Spielstandard + Aus stellt das ursprüngliche Profil wieder her.", "info")
              : !["stock","auto","fsr2","fsr3","fsr4","xess"].includes(scale)
                ? note("Für Realism Spielstandard, Auto, FSR 2/3/4 oder XeSS wählen.", "info")
                : fg !== "off"
                  ? note("Für Realism Frame Generation ausschalten.", "info")
                  : note("DX12 · HDR und externe FG aus. HUD-Farben können sich ändern. Der Testknopf bestätigt diese Bedingungen.", "info"),
        ),
'''

def frontend(original):
    minimal = minimal_frontend(original)
    # The only change relative to the original minimal layout is the existing
    # Realism card. Leave all other controls and the original RPC path intact.
    result = replace_once(minimal, CARD.rstrip(), NATIVE_CARD.rstrip())
    if replace_once(result,NATIVE_CARD.rstrip(),CARD.rstrip()) != minimal:
        raise AssertionError("unrelated menu modification")
    return result

def fixture(path):
    Path(path).write_text("module.exports = ({id,profile,scale,fg,resetRequired,busy,ready,gameStopped,missing,h,note,button,action,changeProfile}) => [\n"+NATIVE_CARD+"];\n", encoding="utf-8")

if __name__=="__main__":
    source,output,test_fixture=map(Path,sys.argv[1:])
    output.write_text(frontend(source.read_text(encoding="utf-8-sig")),encoding="utf-8")
    fixture(test_fixture)
