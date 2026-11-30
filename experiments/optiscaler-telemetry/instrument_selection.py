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
NEW='''            if telemetry_version is not None:
                from deckbild_telemetry_install import ensure
                from install_component import ID
                if telemetry_version != ID or appid != "292030" or scale != "fsr4" or fg not in ("off", "xe"):
                    raise ValueError("Experimentelle Grafikdaten sind für dieses Profil nicht freigegeben.")
                ensure(patcher.home, getattr(decky, "DECKY_USER", None))
            entries = library.newest_first(patcher.library.installed())
            from deckbild_telemetry_policy import select_opti_entry
            entry = select_opti_entry(entries, appid, scale, fg, telemetry_version)'''
SIGNATURE='    def _apply(self, appid, scale, fg, options):'
NEW_SIGNATURE='    def _apply(self, appid, scale, fg, options, telemetry_version=None):'

def instrument(src):
    for anchor in (OLD,SIGNATURE):
        if src.count(anchor)!=1:raise ValueError("Unexpected DeckBild source")
    result=src.replace(SIGNATURE,NEW_SIGNATURE,1).replace(OLD,NEW,1)
    rpc_anchor='    async def apply(self, appid, scale, fg, options):'
    if result.count(rpc_anchor)!=1:raise ValueError("Unexpected apply RPC")
    rpc='''    async def telemetry_apply(self, appid, scale, fg, options, confirmed=False):
        if confirmed is not True or appid != "292030" or scale != "fsr4" or fg not in ("off", "xe"):
            return {"error": "Nur Witcher 3 DX12 mit FSR 4 und optional XeFG freigegeben."}
        from install_component import ID
        try:
            return await self._run(self._apply, appid, scale, fg, options, ID)
        except ValueError as exc:
            return {"error": str(exc)}
        except Exception as exc:
            decky.logger.exception("DeckBild: Experimentelles Anwenden fehlgeschlagen")
            return {"error": f"Technischer Fehler ({type(exc).__name__}): {str(exc)[:300]}"}

'''
    result=result.replace(rpc_anchor,rpc+rpc_anchor,1)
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
    print("Experimental RPC validated on source only; no files installed or release generated.")
