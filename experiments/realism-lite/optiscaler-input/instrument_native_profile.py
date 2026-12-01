"""CI-only native profile overlay on the existing Realism backend.
Requires a separately pinned native-capable host candidate. Never use on the
0.3.66 published DLL. No release, no game writes by this transform itself.
"""
import ast
from instrument_current import replace_once

def instrument_native(src):
    src=replace_once(src,'or scale not in SCALE:', 'or (scale not in SCALE and scale != "stock"):')
    src=replace_once(src,'        use_opti = scale in SCALE',
        '        native_realism = realism_version is not None and scale == "stock"\n        use_opti = scale in SCALE or native_realism')
    src=replace_once(src,'allow_native=standalone)', 'allow_native=standalone or native_realism)')
    src=replace_once(src,'state.get("scale") == "stock" and state.get("phase") == "done"',
        'state.get("scale") == "stock" and not state.get("native_realism") and state.get("phase") == "done"')
    # A stock route with the managed proxy is not an unpatched stock profile.
    src=replace_once(src,'        original = state.get("original", options)',
        '''        original = state.get("original", options)
        if native_realism:
            from realism_profile_policy import FLAGS, NATIVE_FLAGS, NATIVE_AUTO_FLAGS, FG_DIAGNOSTIC_FLAGS
            if any(k in original for k in FLAGS + NATIVE_FLAGS + NATIVE_AUTO_FLAGS + FG_DIAGNOSTIC_FLAGS) or re.search(r"WINEDLLOVERRIDES|SteamDeck\\s*=|PROTON_FSR4_UPGRADE", original, re.I):
                raise ValueError("Native Realism benötigt unveränderte Grafik-Startoptionen.")''')
    old='''            if realism_version is not None:
                from realism_pin import ID
                from realism_profile_policy import select
                entry = select(entries, appid, fg, realism_version, confirmed=True, sdr=True, external_fg_off=True, hud_accepted=True, approved_id=ID)'''
    src=replace_once(src,old,'''            if native_realism:
                from realism_pin import ID
                from realism_profile_policy import native_profile
                entry, native_env = native_profile(entries, {}, appid, scale, fg, realism_version,
                    dll_name=opti_proxy, renderer="dx12", native_host_verified=True,
                    confirmed=True, sdr=True, external_fg_off=True, hud_accepted=True, approved_id=ID)
            elif realism_version is not None:
                from realism_pin import ID
                from realism_profile_policy import select
                entry = select(entries, appid, fg, realism_version, confirmed=True, sdr=True, external_fg_off=True, hud_accepted=True, approved_id=ID)''')
    old='''            profile_libraries(scale, opti_fg, entry.family, patcher.library.files_in(source_dir))
            template = (source_dir / "OptiScaler.ini").read_bytes()
            int8_mode = fsr4_int8_mode(template) if entry.family == "0.9" else None
            profile_ini(template, scale, opti_fg, family=entry.family, int8_mode=int8_mode)'''
    src=replace_once(src,old,'''            template = (source_dir / "OptiScaler.ini").read_bytes()
            int8_mode = None
            if not native_realism:
                profile_libraries(scale, opti_fg, entry.family, patcher.library.files_in(source_dir))
                int8_mode = fsr4_int8_mode(template) if entry.family == "0.9" else None
                profile_ini(template, scale, opti_fg, family=entry.family, int8_mode=int8_mode)''')
    old='''            launch = (
                f"WINEDLLOVERRIDES={launch_options.override_entry(opti_proxy)} SteamDeck=0 "
                + ("PROTON_FSR4_UPGRADE=1 " if scale == "fsr4" else "")
                + launch
            )
            if realism_version is not None:
                launch = "DECKBILD_REALISM_INSPECT=1 DECKBILD_REALISM_PREVIEW_SDR=1 " + launch'''
    src=replace_once(src,old,'''            if native_realism:
                launch = " ".join(k+"="+v for k,v in native_env.items()) + " WINEDLLOVERRIDES=dxgi=n,b " + launch
            else:
                launch = (
                    f"WINEDLLOVERRIDES={launch_options.override_entry(opti_proxy)} SteamDeck=0 "
                    + ("PROTON_FSR4_UPGRADE=1 " if scale == "fsr4" else "")
                    + launch
                )
                if realism_version is not None:
                    launch = "DECKBILD_REALISM_INSPECT=1 DECKBILD_REALISM_PREVIEW_SDR=1 " + launch''')
    src=replace_once(src,'            pending["opti_proxy"] = opti_proxy',
        '            pending["opti_proxy"] = opti_proxy\n        if native_realism:\n            pending["native_realism"] = True')
    src=replace_once(src,'            or (scale == "fsr4") != (state.get("scale") == "fsr4")',
        '            or (scale == "fsr4") != (state.get("scale") == "fsr4")\n            or native_realism != bool(state.get("native_realism"))')
    src=replace_once(src,'        # The selected version\'s template already confirmed these keys are supported.',
        '''        if native_realism:
            # The proxy exits before normal OptiScaler hooks in native mode.
            # Do not synthesize a 1:1 upscaler profile or rewrite the INI.
            pending["files_ready"] = True
            atomic(path, json.dumps(pending).encode())
            return pending
        # The selected version's template already confirmed these keys are supported.''')
    src=replace_once(src,'and fg == "off" and scale in SCALE):',
        'and fg == "off" and (scale in SCALE or scale == "stock")):')
    ast.parse(src)
    return src
