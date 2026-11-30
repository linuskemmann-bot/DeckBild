"""Selection policy for a future, explicitly approved telemetry component.

All experimental IDs are excluded from the ordinary newest-version selection.
A separate trusted installer and manifest verification are still required.
"""
import re

EXPERIMENTAL=re.compile(r"telemetry-0\.9\.5-[a-f0-9]{12}")

def select_opti_entry(entries, appid, scale, fg, telemetry_version=None):
    if telemetry_version is None:
        normal=[entry for entry in entries if not str(entry.id).startswith("telemetry-")]
        if not normal:raise ValueError("Öffne Updates und installiere zuerst OptiScaler.")
        return normal[0]
    if (str(appid)!="292030" or scale!="fsr4" or fg not in ("off","xefg")
            or not isinstance(telemetry_version,str) or not EXPERIMENTAL.fullmatch(telemetry_version)):
        raise ValueError("Experimentelle Grafikdaten sind für dieses Profil nicht freigegeben.")
    matches=[entry for entry in entries if entry.id==telemetry_version and entry.family=="0.9"]
    if len(matches)!=1:raise ValueError("Passende experimentelle OptiScaler-Version fehlt.")
    return matches[0]
