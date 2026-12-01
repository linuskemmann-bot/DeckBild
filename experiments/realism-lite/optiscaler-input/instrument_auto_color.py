"""CI-only overlay, never applied to a published or unverified candidate."""
import ast
from instrument_current import replace_once

def instrument_auto(src):
    src=replace_once(src,"telemetry_version=None, realism_version=None):",
        "telemetry_version=None, realism_version=None, realism_auto_color=False):")
    src=replace_once(src,'        native_realism = realism_version is not None and scale == "stock"',
        '''        native_realism = realism_version is not None and scale == "stock"
        if realism_auto_color is not False:
            from realism_pin import AUTO_COLOR_CI
            if realism_auto_color is not True or not native_realism or AUTO_COLOR_CI is not True:
                raise ValueError("HDR-Testprofil nicht freigegeben.")''')
    src=replace_once(src,'confirmed=True, sdr=True, external_fg_off=True, hud_accepted=True, approved_id=ID)\n            elif realism_version',
        'confirmed=True, sdr=not realism_auto_color, external_fg_off=True, hud_accepted=True, approved_id=ID,\n                    auto_color=realism_auto_color, auto_host_verified=realism_auto_color)\n            elif realism_version')
    src=replace_once(src,'            pending["native_realism"] = True',
        '            pending["native_realism"] = True\n            pending["realism_auto_color"] = realism_auto_color')
    src=replace_once(src,'    async def apply(self, appid, scale, fg, options):',
        '''    async def realism_auto_apply(self, appid, scale, fg, options, confirmed=False, auto_color=False, external_fg_off=False, hud_accepted=False):
        if not (confirmed is True and auto_color is True and external_fg_off is True and hud_accepted is True and appid == "292030" and fg == "off" and scale == "stock"):
            return {"error": "Nur bestätigter nativer DX12-Farbraumtest ohne Frame Generation."}
        from realism_pin import ID, AUTO_COLOR_CI
        if AUTO_COLOR_CI is not True:
            return {"error": "HDR-Testkandidat nicht freigegeben."}
        try:
            return await self._run(self._apply, appid, scale, fg, options, None, ID, True)
        except Exception as exc:
            return {"error": str(exc)[:300]}

    async def apply(self, appid, scale, fg, options):''')
    ast.parse(src)
    return src
