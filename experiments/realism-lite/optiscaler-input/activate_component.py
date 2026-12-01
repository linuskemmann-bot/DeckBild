"""Exact-release source overlay for the pinned experimental OptiScaler.
Never patches an installed plugin or game. Used only on a temporary CI checkout.
"""
import ast
from pathlib import Path

from candidate_pin import ID,DLL_SHA,ORIGIN

def replace_once(src,old,new):
    if src.count(old)!=1:raise ValueError("unexpected source anchor: "+old[:100])
    return src.replace(old,new,1)

def overlay_domain(src):
    old="    return installed if installed.family in FAMILIES and installed.channel in CHANNELS else None"
    new=f'''    if installed.channel == "realism":
        return installed if (installed.id == "{ID}" and installed.family == "0.9"
            and installed.version == "0.9.5" and installed.date == "20261116"
            and installed.sha256 == "{DLL_SHA}" and installed.source_url == "{ORIGIN}") else None
'''+old
    src=replace_once(src,old,new)
    # Any generic default selection must exclude the experimental component.
    default="    newest = newest_first(installed)\n    return newest[0] if newest else None"
    existing="    newest = newest_first([e for e in installed if e.channel != 'telemetry'])\n    return newest[0] if newest else None"
    anchor=existing if existing in src else default
    src=replace_once(src,anchor,"    newest = newest_first([e for e in installed if e.channel not in ('realism','telemetry')])\n    return newest[0] if newest else None")
    return src

def overlay_patcher(src):
    old="        installed = self.library.installed()\n        if version_id:"
    new=f'''        installed = self.library.installed()
        if version_id and str(version_id).startswith("realism-"):
            if version_id != "{ID}" or steam_game is None or str(steam_game.appid) != "292030" or dll_name != "dxgi.dll":
                return _error("Experimentelle OptiScaler-Version nur für das freigegebene Witcher-DX12-Profil.")
        elif not version_id:
            if str(files.read_json(marker_path).get("optiscaler_version", "")).startswith("realism-"):
                return _error("Experimentelles Profil benötigt eine ausdrückliche Versionsauswahl.")
            installed = [e for e in installed if e.channel != "realism"]
        if version_id:'''
    # Current DeckBild already contains a telemetry branch. Insert Realism
    # before it, preserving the existing explicit telemetry validation.
    current='        installed = self.library.installed()\n        if version_id and str(version_id).startswith("telemetry-"):'
    if current in src:
        head=new[:new.index("        elif not version_id:")]
        src=replace_once(src,current,head+'        elif version_id and str(version_id).startswith("telemetry-"):')
        src=replace_once(src,'.startswith("telemetry-"):\n                return _error("Experimentelles Profil benötigt eine ausdrückliche Versionsauswahl.")','.startswith(("telemetry-","realism-")):\n                return _error("Experimentelles Profil benötigt eine ausdrückliche Versionsauswahl.")')
        src=replace_once(src,'installed = [e for e in installed if e.channel != "telemetry"]','installed = [e for e in installed if e.channel not in ("telemetry","realism")]')
    else:
        src=replace_once(src,old,new)
    old="        family = library.FAMILIES[entry.family]\n        source = self.library.version_dir(entry.id) / library.FILES_DIRNAME"
    new=old+f'''
        if entry.channel == "realism":
            from hashlib import sha256
            binary = source / "OptiScaler.dll"
            if binary.is_symlink() or not binary.is_file() or binary.stat().st_size > 128*1024*1024:
                return _error("Experimentelle Bibliothek fehlt oder ist ungültig.")
            if sha256(binary.read_bytes()).hexdigest() != "{DLL_SHA}":
                return _error("Experimentelle Bibliothek wurde verändert.")
'''
    return replace_once(src,old,new)

def write_overlay(path,transform):
    source=path.read_text(encoding="utf-8-sig")
    result=transform(source)
    ast.parse(result)
    path.write_text(result,encoding="utf-8")

def apply(root):
    root=Path(root)
    write_overlay(root/"deckyscaler/domain/library.py",overlay_domain)
    write_overlay(root/"deckyscaler/application/patcher.py",overlay_patcher)
    print("Explicit experimental entry and actual patcher guard installed in temporary CI source.")
