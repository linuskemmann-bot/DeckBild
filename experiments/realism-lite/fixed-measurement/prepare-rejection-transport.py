"""Apply a bounded optional rejection extension to COPIES of Host/LAB schemas
and Host parser. Old reports stay valid. Diagnostic data never count as readbacks.
"""
from pathlib import Path
import sys, tempfile, subprocess
def once(s,a,b):
    if s.count(a)!=1:raise ValueError("unexpected qualified source: "+a[:100])
    return s.replace(a,b)
SCHEMA_EXTENSION='''TEXTURE_FIELDS=("ffx_type","ffx_format","ffx_flags","ffx_depth","ffx_mips","ffx_state","ffx_width","ffx_height","native_dimension","native_format","native_flags","native_array","native_mips","native_samples","native_layout","native_width","native_height")
GATE_FIELDS=("mask","phase","list_identity","same_device","region_valid","reset")
def texture_rejection(v):
    require(type(v) is dict and set(v)=={"revision","sequence","code","motion","depth","gates"})
    uint(v["revision"],1,1);uint(v["sequence"],1,32);uint(v["code"],4,5)
    for k in ("motion","depth"):
        t=v[k];require(type(t) is dict and set(t)==set(TEXTURE_FIELDS))
        for name,value in t.items():uint(value,0,2**64-1 if name=="native_width" else 2**32-1)
    g=v["gates"];require(type(g) is dict and set(g)==set(GATE_FIELDS))
    uint(g["mask"],0,511);uint(g["phase"],0,6)
    for k in GATE_FIELDS[2:]:uint(g[k],0,1)
    return v
'''
def schema(s):
    s=once(s,"def canonical(v,run):",SCHEMA_EXTENSION+"def canonical(v,run):")
    s=once(s,'set(v) in (set(empty(run)),set(empty(run))|{"admission"})','set(empty(run))<=set(v)<=set(empty(run))|{"admission","texture_rejections"}')
    anchor='    require(v["source"]=="ffx_provider_same_list"'
    s=once(s,anchor,'''    if "texture_rejections" in v:
        t=v["texture_rejections"];require(type(t) is list and 0<len(t)<=32)
        previous=0
        for item in t:
            texture_rejection(item);require(item["sequence"]>previous);previous=item["sequence"]
'''+anchor)
    return s
PARSER_EXTENSION='''REJECTION_MARKER="DeckBild Realism live texture rejection: stage=live_texture_rejection "
def parse_texture_rejection(line,run):
    payload=line.split(REJECTION_MARKER,1)[1];require(len(payload)<=1000)
    fields={}
    for token in payload.split():
        k,sep,v=token.partition("=");require(bool(sep) and k not in fields);fields[k]=v
    require(set(fields)=={"revision","sequence","run","code","motion","depth","gates"})
    if fields.pop("run")!=run:return None
    def named(value,names):
        nums=value.split(",");require(len(nums)==len(names));return dict(zip(names,(uint(n) for n in nums)))
    return texture_rejection({"revision":uint(fields["revision"]),"sequence":uint(fields["sequence"]),
        "code":uint(fields["code"]),"motion":named(fields["motion"],TEXTURE_FIELDS),
        "depth":named(fields["depth"],TEXTURE_FIELDS),"gates":named(fields["gates"],GATE_FIELDS)})
'''
def parser(s):
    s=once(s,"LIMIT,require,admission","LIMIT,require,admission,texture_rejection,TEXTURE_FIELDS,GATE_FIELDS")
    s=once(s,"def reduce_live(raw,run):",PARSER_EXTENSION+"def reduce_live(raw,run):")
    s=once(s,"last_admission=0","last_admission=0;last_rejection=0")
    s=once(s,"            if ADMISSION_MARKER in line:",'''            if REJECTION_MARKER in line:
                x=parse_texture_rejection(line,run)
                if x is None:continue
                require(x["sequence"]>last_rejection)
                a=d.setdefault("texture_rejections",[])
                require(len(a)<32);a.append(x);last_rejection=x["sequence"];continue
            if ADMISSION_MARKER in line:''')
    return s
def prepare(host_schema,host_parser,lab_schema):
    hs,hp,ls=(p.read_text() for p in (host_schema,host_parser,lab_schema))
    if hs!=ls:raise ValueError("Host and Lab schema drift")
    h2,p2,l2=schema(hs),parser(hp),schema(ls)
    for p,s in ((host_schema,h2),(host_parser,p2),(lab_schema,l2)):p.write_text(s)
    assert h2==l2
def selftest(host_schema,host_parser,lab_schema):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);lab=root/"lab";lab.mkdir()
        hs=root/"live_readback_schema.py";hp=root/"live_readback_parser.py";ls=lab/hs.name
        for src,dst in zip((host_schema,host_parser,lab_schema),(hs,hp,ls)):dst.write_bytes(src.read_bytes())
        prepare(hs,hp,ls)
        code=r'''from live_readback_parser import reduce_live
from live_readback_schema import canonical,empty
run="a"*32
prefix="DeckBild Realism live texture rejection: stage=live_texture_rejection revision=1 sequence=1 run="+run+" code=5 "
motion="2,18,0,1,1,4,853,533,3,34,32,1,1,1,0,853,533"
depth="2,28,0,1,1,4,853,533,3,19,2,1,1,1,0,853,533"
line=prefix+"motion="+motion+" depth="+depth+" gates=507,0,1,1,1,0"
old="DeckBild Realism live admission: stage=live_readback_admission revision=2 sequence=1 run="+run+" code=5 mask=3 phase=0"
r=reduce_live((old+"\n"+line).encode(),run)
assert r["rows"]==[] and r["malformed"]==0 and r["admission"][0]["code"]==5
assert r["texture_rejections"][0]["motion"]["native_flags"]==32
assert r["texture_rejections"][0]["gates"]["mask"]==507
assert canonical(empty(run),run)==empty(run)
assert "texture_rejections" not in reduce_live(line.replace(run,"b"*32).encode(),run)
assert reduce_live((line+"\n"+line).encode(),run)["malformed"]==1
assert reduce_live(line.replace("gates=507","gates=512").encode(),run)["malformed"]==1
assert reduce_live(line.replace("motion=2,18","motion=2").encode(),run)["malformed"]==1
assert reduce_live(line.replace("sequence=1","sequence=33").encode(),run)["malformed"]==1
assert reduce_live(line.replace("code=5","code=23").encode(),run)["malformed"]==1
import json
print(json.dumps(r))
'''
        out=subprocess.check_output([sys.executable,"-c",code],cwd=root,text=True)
        subprocess.run([sys.executable,"-c",'import sys,json;from live_readback_schema import canonical;v=json.load(sys.stdin);canonical(v,"a"*32);assert v["rows"]==[]',],cwd=lab,input=out,text=True,check=True)
        print("PASS optional bounded rejection transport, host/lab canonical agreement, stale/invalid rejection, no positive readbacks")
if __name__=="__main__":
    paths=list(map(Path,sys.argv[2:]))
    if len(paths)!=3:raise SystemExit("usage: --test|--prepare host_schema host_parser lab_schema")
    if sys.argv[1]=="--test":selftest(*paths)
    elif sys.argv[1]=="--prepare":prepare(*paths)
    else:raise SystemExit("unknown mode")
