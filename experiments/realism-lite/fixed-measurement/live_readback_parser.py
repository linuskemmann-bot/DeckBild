"""Parse only fixed bounded aggregate receipts from a session-bounded safe log."""
import re
from live_readback_schema import empty,canonical,row,ROW,PLANAR,LIMIT,require,admission
MARKER="DeckBild Realism live readback: stage=live_depth_motion "
def num(s):
    require(re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?",s))
    return float(s)
def uint(s):
    require(re.fullmatch(r"[0-9]{1,20}",s));return int(s)
def parse(line,run):
    if MARKER not in line:return None
    payload=line.split(MARKER,1)[1];require(len(payload)<=1800)
    fields={}
    for token in payload.split():
        k,sep,v=token.partition("=");require(bool(sep) and k not in fields);fields[k]=v
    require(set(fields) in (ROW|{'run'},ROW|PLANAR|{'run'}))
    if fields.pop('run')!=run:return None
    out={}
    for k in ("generation","copy_bytes","readback_bytes",*sorted(PLANAR&set(fields))):out[k]=uint(fields[k])
    for k in ("render","depth","motion","grid"):
        p=fields[k].split("x");require(len(p)==2);out[k]=[uint(x) for x in p]
    p=fields["scale"].split(",");require(len(p)==2);out["scale"]=[num(x) for x in p]
    p=fields["counters"].split(",");require(len(p)==45);out["counters"]=[uint(x) for x in p]
    for k in ("fence_verified","reset_verified","raw_buffer_exported","model_execution"):
        require(fields[k] in ("0","1"));out[k]=fields[k]=="1"
    return row(out)
ADMISSION_MARKER="DeckBild Realism live admission: stage=live_readback_admission "
def parse_admission(line,run):
    if ADMISSION_MARKER not in line:return None
    payload=line.split(ADMISSION_MARKER,1)[1];require(len(payload)<=240)
    fields={}
    for token in payload.split():
        k,sep,v=token.partition("=");require(bool(sep) and k not in fields);fields[k]=v
    require(set(fields)=={"revision","sequence","run","code","mask","phase"})
    scope=fields.pop("run")
    if scope not in ("none",run):return None
    return admission({**{k:uint(v) for k,v in fields.items()},"lease_bound":scope==run})
def reduce_live(raw,run):
    require(type(raw) is bytes and len(raw)<=16*1024*1024)
    d=empty(run);last=0;last_admission=0
    for line in raw.decode("utf-8",errors="replace").splitlines():
        try:
            if ADMISSION_MARKER in line:
                x=parse_admission(line,run)
                if x is None:continue
                require(x["sequence"]>last_admission);last_admission=x["sequence"]
                a=d.setdefault("admission",[])
                require(len(a)<64);a.append(x);continue
            x=parse(line,run)
            if x is None:continue
            require(x["generation"]>last);last=x["generation"]
            if len(d["rows"])>=LIMIT:d["truncated"]=True;continue
            d["rows"].append(x)
        except (ValueError,TypeError,OverflowError):d["malformed"]+=1
    return canonical(d,run)
