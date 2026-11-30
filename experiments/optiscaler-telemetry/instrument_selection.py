"""Experimental DeckBild source adapter: opt-in version selection only.

This intentionally does not download, install, replace, or activate DLLs.
The existing patcher still owns any future profile transitions.
"""
import argparse, ast, hashlib, io, pathlib, zipfile

EXPECTED="de22b05403bf81600079cb4db6693d0906c0bb23fee6a9feed3e01540672dc79"
OLD='''            entries = library.newest_first(patcher.library.installed())
            if not entries:
                raise ValueError("Öffne Updates und installiere zuerst OptiScaler.")
            entry = entries[0]'''
NEW='''            entries = library.newest_first(patcher.library.installed())
            from deckbild_telemetry_policy import select_opti_entry
            entry = select_opti_entry(entries, appid, scale, fg, telemetry_version)'''
SIGNATURE='    def _apply(self, appid, scale, fg, options):'
NEW_SIGNATURE='    def _apply(self, appid, scale, fg, options, telemetry_version=None):'

def instrument(src):
    for anchor in (OLD,SIGNATURE):
        if src.count(anchor)!=1:raise ValueError("Unexpected DeckBild source")
    result=src.replace(SIGNATURE,NEW_SIGNATURE,1).replace(OLD,NEW,1)
    ast.parse(result)
    return result

def verify_archive(path):
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=EXPECTED:raise ValueError("Unexpected release hash")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        src=z.read("DeckBild/main.py").decode("utf-8-sig")
        return instrument(src)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("archive",type=pathlib.Path)
    a=p.parse_args()
    patched=verify_archive(a.archive)
    print("Verified exact 0.3.57 source and validated optional selection hook with AST.")
    print("No files installed, no new RPC exposed, no release generated.")
