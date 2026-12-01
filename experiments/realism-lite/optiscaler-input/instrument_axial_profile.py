"""Only for separately pinned axial SDR host packages, not released DLLs."""
import ast
from instrument_current import replace_once
def instrument_axial(src):
    # Apply directly to native overlay, deliberately without auto-color RPC.
    src=replace_once(src,'        original = state.get("original", options)',
        '''        original = state.get("original", options)
        if realism_version is not None:
            from realism_pin import AXIAL_SDR_CI
            from realism_profile_policy import FLAGS, NATIVE_FLAGS, NATIVE_AUTO_FLAGS, FG_DIAGNOSTIC_FLAGS
            if AXIAL_SDR_CI is not True:
                raise ValueError("Axialer SDR-Kandidat nicht freigegeben.")
            if any(k in original for k in FLAGS + NATIVE_FLAGS + NATIVE_AUTO_FLAGS + FG_DIAGNOSTIC_FLAGS):
                raise ValueError("Realism benötigt konfliktfreie Grafik-Startoptionen.")''')
    src=replace_once(src,'            versions.insert(0, entry.id)',
        '''            if realism_version is not None:
                launch = "DECKBILD_REALISM_AXIAL_SDR=1 " + launch
            versions.insert(0, entry.id)''')
    ast.parse(src)
    return src
