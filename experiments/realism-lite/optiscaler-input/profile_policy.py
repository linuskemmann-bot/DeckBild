"""Pure candidate-selection and launch-profile policy, no game modification."""
import re
ID=re.compile(r"realism-0\.9\.5-[0-9a-f]{12}\Z")
FLAGS=("DECKBILD_REALISM_INSPECT","DECKBILD_REALISM_PREVIEW_SDR","DECKBILD_REALISM_SHADOW_SDR","DECKBILD_REALISM_KERNEL_CHECK")
def select(entries,app_id,fg,requested=None,*,confirmed=False,sdr=False,external_fg_off=False,hud_accepted=False,approved_id=None):
    if requested is None:
        normal=[e for e in entries if not str(e.id).startswith(("realism-","telemetry-"))]
        if not normal:raise ValueError("Stable OptiScaler missing")
        return normal[0]
    if not (isinstance(requested,str) and ID.fullmatch(requested) and requested==approved_id and str(app_id)=="292030" and fg=="off"
            and confirmed is True and sdr is True and external_fg_off is True and hud_accepted is True):
        raise ValueError("Realism test profile not approved")
    matches=[e for e in entries if e.id==requested and e.family=="0.9" and e.channel=="realism"]
    if len(matches)!=1:raise ValueError("Candidate missing or ambiguous")
    return matches[0]
def environment(base,*,preview=False):
    """Call preview=True only after explicit selection and approval."""
    out=dict(base)
    for k in FLAGS:out.pop(k,None)
    if preview:
        out["DECKBILD_REALISM_INSPECT"]="1"
        out["DECKBILD_REALISM_PREVIEW_SDR"]="1"
    return out
