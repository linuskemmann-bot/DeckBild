"""Pure candidate-selection and launch-profile policy, no game modification."""
import re
ID=re.compile(r"realism-0\.9\.5-[0-9a-f]{12}\Z")
FLAGS=("DECKBILD_REALISM_INSPECT","DECKBILD_REALISM_PREVIEW_SDR","DECKBILD_REALISM_SHADOW_SDR","DECKBILD_REALISM_KERNEL_CHECK")
NATIVE_FLAGS=("DECKBILD_REALISM_NATIVE_PROBE","DECKBILD_REALISM_NATIVE_PREVIEW_SDR")
NATIVE_AUTO_FLAGS=("DECKBILD_REALISM_NATIVE_PREVIEW_AUTO_COLOR",)
FG_DIAGNOSTIC_FLAGS=("DECKBILD_REALISM_FG_INSPECT","DECKBILD_REALISM_GPU_TIMING","DECKBILD_REALISM_AXIAL_SDR","DECKBILD_REALISM_AUTO_MODEL","DECKBILD_REALISM_NATIVE_STAGE")
def _select(entries,app_id,fg,requested=None,*,confirmed=False,color_permitted=False,external_fg_off=False,hud_accepted=False,approved_id=None):
    if requested is None:
        normal=[e for e in entries if not str(e.id).startswith(("realism-","telemetry-"))]
        if not normal:raise ValueError("Stable OptiScaler missing")
        return normal[0]
    if not (isinstance(requested,str) and ID.fullmatch(requested) and requested==approved_id and str(app_id)=="292030" and fg=="off"
            and confirmed is True and color_permitted is True and external_fg_off is True and hud_accepted is True):
        raise ValueError("Realism test profile not approved")
    matches=[e for e in entries if e.id==requested and e.family=="0.9" and e.channel=="realism"]
    if len(matches)!=1:raise ValueError("Candidate missing or ambiguous")
    return matches[0]
def select(entries,app_id,fg,requested=None,*,confirmed=False,sdr=False,external_fg_off=False,hud_accepted=False,approved_id=None):
    return _select(entries,app_id,fg,requested,confirmed=confirmed,color_permitted=sdr is True,
                   external_fg_off=external_fg_off,hud_accepted=hud_accepted,approved_id=approved_id)
def select_auto_model(entries,app_id,fg,requested,*,confirmed=False,auto_color=False,external_fg_off=False,hud_accepted=False,approved_id=None,dual_host_verified=False):
    if requested is None or auto_color is not True or dual_host_verified is not True:
        raise ValueError("Dual-model route not approved")
    return _select(entries,app_id,fg,requested,confirmed=confirmed,color_permitted=True,
                   external_fg_off=external_fg_off,hud_accepted=hud_accepted,approved_id=approved_id)
def environment(base,*,preview=False):
    """Call preview=True only after explicit selection and approval."""
    out=dict(base)
    for k in FLAGS+NATIVE_FLAGS+NATIVE_AUTO_FLAGS+FG_DIAGNOSTIC_FLAGS:out.pop(k,None)
    if preview:
        out["DECKBILD_REALISM_INSPECT"]="1"
        out["DECKBILD_REALISM_PREVIEW_SDR"]="1"
    return out

def native_profile(entries,base,app_id,scale,fg,requested,*,dll_name,renderer,
                   native_host_verified=False,confirmed=False,sdr=False,
                   external_fg_off=False,hud_accepted=False,approved_id=None,
                   auto_color=False,auto_host_verified=False):
    """Plan an isolated stock preview; no DLL or launch-option writes.

    approved_id must be pinned to a verified native-capable CI artifact by
    the future package builder, not inferred from a version string or UI.
    Runtime DXGI/queue/encoding checks still decide whether output is safe.
    """
    if not (scale=="stock" and dll_name=="dxgi.dll" and renderer=="dx12"
            and native_host_verified is True and requested is not None):
        raise ValueError("Native Realism route not approved")
    if auto_color is True:
        if sdr is not False or auto_host_verified is not True:
            raise ValueError("Automatic color route not approved")
    elif auto_color is not False or sdr is not True:
        raise ValueError("Explicit SDR or automatic color consent required")
    entry=_select(entries,app_id,fg,requested,confirmed=confirmed,color_permitted=True,
                  external_fg_off=external_fg_off,hud_accepted=hud_accepted,
                  approved_id=approved_id)
    out=environment(base)
    if auto_color:
        out[NATIVE_FLAGS[0]]="1"
        out[NATIVE_AUTO_FLAGS[0]]="1"
    else:
        out.update(dict.fromkeys(NATIVE_FLAGS,"1"))
    return entry,out
