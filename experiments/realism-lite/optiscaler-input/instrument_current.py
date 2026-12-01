"""Pin-verified v0.3.62 main.py overlay. No device installation."""
import ast
def replace_once(s,a,b):
    if s.count(a)!=1:raise ValueError("unexpected source anchor: "+a[:100])
    return s.replace(a,b,1)
def instrument(src):
    src=replace_once(src,'    def _apply(self, appid, scale, fg, options, telemetry_version=None):',
        '    def _apply(self, appid, scale, fg, options, telemetry_version=None, realism_version=None):')
    src=replace_once(src,'        use_opti = scale in SCALE',
        '''        if realism_version is not None:
            from realism_pin import ID
            if realism_version != ID or appid != "292030" or fg != "off" or telemetry_version is not None or scale not in SCALE:
                raise ValueError("Realism-Testprofil nicht freigegeben.")
        use_opti = scale in SCALE''')
    old='''            if telemetry_version is not None:
                from deckbild_telemetry_install import ensure
                from install_component import ID'''
    src=replace_once(src,old,'''            if realism_version is not None:
                from realism_install import ensure
                ensure(patcher.home, getattr(decky, "DECKY_USER", None))
            if telemetry_version is not None:
                from deckbild_telemetry_install import ensure
                from install_component import ID''')
    src=replace_once(src,'            entry = select_opti_entry(entries, appid, scale, fg, telemetry_version)', '''            if realism_version is not None:
                from realism_pin import ID
                from realism_profile_policy import select
                entry = select(entries, appid, fg, realism_version, confirmed=True, sdr=True, external_fg_off=True, hud_accepted=True, approved_id=ID)
            else:
                entry = select_opti_entry([e for e in entries if e.channel != "realism"], appid, scale, fg, telemetry_version)''')
    src=replace_once(src,'            versions.insert(0, entry.id)', '''            if realism_version is not None:
                launch = "DECKBILD_REALISM_INSPECT=1 DECKBILD_REALISM_PREVIEW_SDR=1 " + launch
            versions.insert(0, entry.id)''')
    src=replace_once(src,'    async def apply(self, appid, scale, fg, options):', '''    async def realism_apply(self, appid, scale, fg, options, confirmed=False, sdr=False, external_fg_off=False, hud_accepted=False):
        if not (confirmed is True and sdr is True and external_fg_off is True and hud_accepted is True and appid == "292030" and fg == "off" and scale in SCALE):
            return {"error": "Nur bestätigter Witcher-DX12-SDR-Test ohne Frame Generation; HUD-Farben können sich ändern."}
        from realism_pin import ID
        try:
            return await self._run(self._apply, appid, scale, fg, options, None, ID)
        except ValueError as exc:
            return {"error": str(exc)}
        except Exception as exc:
            decky.logger.exception("DeckBild: Realism-Test fehlgeschlagen")
            return {"error": f"Technischer Fehler ({type(exc).__name__}): {str(exc)[:300]}"}

    async def apply(self, appid, scale, fg, options):''')
    ast.parse(src)
    return src
