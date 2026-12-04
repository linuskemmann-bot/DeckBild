"""Reduce a session-bounded safe log prefix into the strict descriptor schema."""
import re
from direct_input_schema import empty,canonical,row,FIELDS,SCALARS,SIZE,INT,MAX_ROWS,ROUTES,require
MARKER="DeckBild Realism game input: stage=game_ffx_input "
def num(s):
    if s=="null":return None
    require(re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?",s))
    return float(s)
def uint(s):
    require(re.fullmatch(r"[0-9]{1,20}",s))
    return int(s)
def parse(line):
    if MARKER not in line:return None
    payload=line.split(MARKER,1)[1]
    require(len(payload)<=1800)
    fields={}
    for token in payload.split():
        k,sep,v=token.partition("=");require(bool(sep) and k not in fields);fields[k]=v
    require(set(fields)==FIELDS|{"execution"} and fields.pop("execution")=="0")
    out={}
    for k in ("route","sequence",*INT,"optional_mask"):out[k]=uint(fields[k])
    for k in SIZE:
        p=fields[k].split("x");require(len(p)==2);out[k]=[uint(x) for x in p]
    for k in ("motion_scale","jitter"):
        p=fields[k].split(",");require(len(p)==2);out[k]=[num(x) for x in p]
    for k in SCALARS:out[k]=num(fields[k])
    require(fields["reset"] in ("0","1"));out["reset"]=fields["reset"]=="1"
    return row(out)
def reduce_direct(raw,run):
    require(type(raw) is bytes and len(raw)<=16*1024*1024)
    d=empty(run);last={r:0 for r in ROUTES};counts={r:0 for r in ROUTES}
    for line in raw.decode("utf-8",errors="replace").splitlines():
        try:
            x=parse(line)
            if x is None:continue
            r=x["route"];require(x["sequence"]>last[r]);last[r]=x["sequence"]
            if counts[r]>=MAX_ROWS:d["truncated"]=True;continue
            counts[r]+=1;d["rows"].append(x)
        except (ValueError,TypeError,OverflowError):d["malformed"]+=1
    return canonical(d,run)
