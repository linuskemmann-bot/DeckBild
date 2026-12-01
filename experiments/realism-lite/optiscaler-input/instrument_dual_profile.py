"""Dual-model CI package, only with exact separately embedded candidate.
Existing single Realism button and normal rollback remain unchanged.
"""
import ast
from instrument_current import replace_once
def instrument_dual(src):
    src=replace_once(src,'        original = state.get("original", options)',
        '''        original = state.get("original", options)
        if realism_version is not None:
            from realism_pin import DUAL_MODEL_CI
            from realism_profile_policy import FLAGS, NATIVE_FLAGS, NATIVE_AUTO_FLAGS, FG_DIAGNOSTIC_FLAGS
            if DUAL_MODEL_CI is not True:
                raise ValueError("Automatische Realism-Modellauswahl nicht freigegeben.")
            if any(k in original for k in FLAGS + NATIVE_FLAGS + NATIVE_AUTO_FLAGS + FG_DIAGNOSTIC_FLAGS):
                raise ValueError("Realism benötigt konfliktfreie Grafik-Startoptionen.")''')
    src=replace_once(src,'confirmed=True, sdr=True, external_fg_off=True, hud_accepted=True, approved_id=ID)\n            elif realism_version',
        'confirmed=True, sdr=False, external_fg_off=True, hud_accepted=True, approved_id=ID, auto_color=True, auto_host_verified=True)\n            elif realism_version')
    src=replace_once(src,'                from realism_profile_policy import select\n                entry = select(entries, appid, fg, realism_version, confirmed=True, sdr=True, external_fg_off=True, hud_accepted=True, approved_id=ID)',
        '                from realism_profile_policy import select_auto_model\n                entry = select_auto_model(entries, appid, fg, realism_version, confirmed=True, auto_color=True, external_fg_off=True, hud_accepted=True, approved_id=ID, dual_host_verified=True)')
    src=replace_once(src,'launch = "DECKBILD_REALISM_INSPECT=1 DECKBILD_REALISM_PREVIEW_SDR=1 " + launch',
        'launch = "DECKBILD_REALISM_INSPECT=1 " + launch')
    src=replace_once(src,'            versions.insert(0, entry.id)',
        '''            if realism_version is not None:
                launch = "DECKBILD_REALISM_AUTO_MODEL=1 " + launch
            versions.insert(0, entry.id)''')
    src=replace_once(src,'    async def realism_apply(self, appid, scale, fg, options, confirmed=False, sdr=False, external_fg_off=False, hud_accepted=False):',
        '    async def realism_apply(self, appid, scale, fg, options, confirmed=False, auto_color=False, external_fg_off=False, hud_accepted=False):')
    src=replace_once(src,'confirmed is True and sdr is True and external_fg_off is True and hud_accepted is True and appid == "292030"',
        'confirmed is True and auto_color is True and external_fg_off is True and hud_accepted is True and appid == "292030"')
    src=replace_once(src,'Nur bestätigter Witcher-DX12-SDR-Test ohne Frame Generation; HUD-Farben können sich ändern.',
        'Nur bestätigter Witcher-DX12-Farbraumtest ohne Frame Generation; HUD-Farben können sich ändern.')
    ast.parse(src)
    return src
