"""Local qualitative visual alpha review. No capture hook, game launch or upload.
A repeated scene is NOT an identical frame. Never compute pixel error or
temporal metrics from separately recorded game screenshots.
"""
import argparse,json,html,tempfile
from pathlib import Path
from PIL import Image
from comparison_campaign import require,fields,canonical_hash,digest,extent,token,sha
from alpha_campaign_gate import manifest
SCHEMA="deckbild-alpha-visual-v1"
ORDER=("off","on","on","off")
SCENES=("daylight","interior","foliage","night","movement","hud")
def freeze(m,settings,scenes):
    manifest(m)
    require(digest(settings),"exact settings digest required")
    require(type(scenes) is list and 1<=len(scenes)<=len(SCENES),"scene count")
    require(all(s in SCENES for s in scenes) and len(set(scenes))==len(scenes),"scene identity")
    return {"schema":SCHEMA,"candidate_sha256":canonical_hash(m),"settings_sha256":settings,
            "extent":m["extent"],"fg_mode":"off","scenes":scenes,"order":list(ORDER),
            "encoding":"sdr_srgb8","capture_scope":"qualitative_game_screenshot"}
def validate(p,m):
    require(fields(p,"schema candidate_sha256 settings_sha256 extent fg_mode scenes order encoding capture_scope"),"visual plan fields")
    require(p==freeze(m,p["settings_sha256"],p["scenes"]),"visual plan mismatch")
    return p
def slots(p):
    return [(scene,i+1,mode) for scene in p["scenes"] for i,mode in enumerate(ORDER)]
def template(p,m):
    validate(p,m)
    return {"schema":SCHEMA,"plan_sha256":canonical_hash(p),"operator_capture_authorized":False,
            "rows":[{"scene":s,"step":i,"mode":mode,"status":"not_run","sha256":None,"settings_sha256":None,
                     "scene_conditions_matched":None,"actual_mode_confirmed":None} for s,i,mode in slots(p)]}
def validate_receipt(p,m,r):
    validate(p,m)
    require(fields(r,"schema plan_sha256 operator_capture_authorized rows") and r["schema"]==SCHEMA and r["plan_sha256"]==canonical_hash(p),"capture plan mismatch")
    require(r["operator_capture_authorized"] is True,"explicit local capture authorization required")
    require(type(r["rows"]) is list and len(r["rows"])==len(slots(p)),"missing capture slots")
    for row,(s,i,mode) in zip(r["rows"],slots(p)):
        require(fields(row,"scene step mode status sha256 settings_sha256 scene_conditions_matched actual_mode_confirmed"),"capture fields")
        require(row["scene"]==s and type(row["step"]) is int and row["step"]==i and row["mode"]==mode,"capture sequence")
        require(row["status"] in ("complete","failed","not_run","unsupported"),"capture status")
        if row["status"]=="complete":
            require(digest(row["sha256"]) and row["settings_sha256"]==p["settings_sha256"],"capture identity or settings mismatch")
            require(type(row["scene_conditions_matched"]) is bool and type(row["actual_mode_confirmed"]) is bool,"capture declaration")
        else:require(all(row[k] is None for k in ("sha256","settings_sha256","scene_conditions_matched","actual_mode_confirmed")),"missing capture has data")
    return r
def capture_name(row):
    return f'{row["scene"]}-{row["step"]}-{row["mode"]}.png'
def read_preview(p,row,root,dst):
    name=capture_name(row);src=root/name
    require(src.is_file() and not src.is_symlink() and 0<src.stat().st_size<=64*1024*1024,"capture file")
    require(sha(src)==row["sha256"],"capture digest")
    with Image.open(src) as im:
        require(im.format=="PNG" and im.mode in ("RGB","RGBA") and list(im.size)==p["extent"],"capture format/extent")
        # No color conversion claims for arbitrary embedded profiles. Refuse
        # HDR/nonstandard profile captures; use a declared SDR screenshot path.
        require(not im.info.get("icc_profile") and not im.info.get("gamma") and not im.info.get("chromaticity"),"unsupported embedded color metadata")
        im.load()
        if im.mode=="RGBA":require(im.getchannel("A").getextrema()==(255,255),"nonopaque capture")
        clean=Image.new("RGB",im.size);clean.paste(im.convert("RGB"))
        clean.save(dst/name,format="PNG")
    require(sha(src)==row["sha256"],"capture changed")
    return name
def review(p,m,r,root,out,authorized=False):
    require(authorized is True,"explicit review permission required")
    validate_receipt(p,m,r)
    require(not out.exists() and not out.is_symlink(),"output exists")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".alpha-review-",dir=out.parent) as temp:
        dest=Path(temp)/"review";dest.mkdir()
        h=["<!doctype html><meta charset=utf-8><title>DeckBild visual alpha</title><style>body{font:16px system-ui;margin:24px;background:#15191e;color:#eef} .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px}figure{margin:0}img{width:100%}figcaption{padding:6px}</style><h1>DeckBild – qualitative alpha review</h1><p>Separately captured game screenshots. Not pixel-aligned. No quantitative quality or performance claim.</p>"]
        rows=[];complete=0;matched=0
        for scene in p["scenes"]:
            h.append(f"<h2>{scene}</h2><div class=grid>")
            scene_rows=[]
            for row in r["rows"]:
                if row["scene"]!=scene:continue
                entry={**row,"preview":None}
                if row["status"]=="complete":
                    name=read_preview(p,row,root,dest);entry["preview"]=name;complete+=1
                    h.append(f'<figure><img src="{name}" alt="{scene} {row["mode"]}"><figcaption>{row["step"]}: {row["mode"]} (operator declared)</figcaption></figure>')
                else:h.append(f'<figure><figcaption>{row["step"]}: {row["mode"]} – {row["status"]}</figcaption></figure>')
                scene_rows.append(entry)
            comparable=all(x["status"]=="complete" and x["scene_conditions_matched"] and x["actual_mode_confirmed"] for x in scene_rows)
            matched+=int(comparable)
            h.append("</div><p>"+("Conditions declared matched; visual review only." if comparable else "Incomplete or unmatched conditions.")+"</p>")
            rows.append({"scene":scene,"conditions_operator_declared_matched":comparable,"captures":scene_rows})
        data={"schema":"deckbild-alpha-visual-review-v1","plan_sha256":canonical_hash(p),"candidate_sha256":canonical_hash(m),
              "status":"complete" if complete==len(r["rows"]) and matched==len(p["scenes"]) else "partial",
              "capture_count":complete,"matched_scene_count":matched,"rows":rows,
              "pixel_alignment_verified":False,"quantitative_metrics":False,"physical_performance_measured":False,
              "runtime_approved":False,"uploaded":False}
        (dest/"review.html").write_text("\n".join(h),encoding="utf-8")
        (dest/"report.json").write_text(json.dumps(data,indent=2,allow_nan=False)+"\n")
        require(not out.exists() and not out.is_symlink(),"output exists")
        dest.rename(out)
    return data
if __name__=="__main__":
    from comparison_run import load,write
    a=argparse.ArgumentParser(description=__doc__);sub=a.add_subparsers(dest="command",required=True)
    f=sub.add_parser("prepare");f.add_argument("candidate",type=Path);f.add_argument("settings_sha256");f.add_argument("out",type=Path);f.add_argument("--scenes",nargs="+",default=list(SCENES))
    f=sub.add_parser("review")
    for k in ("candidate","plan","receipt","captures","out"):f.add_argument(k,type=Path)
    f.add_argument("--authorized-review",action="store_true")
    x=a.parse_args();m=load(x.candidate)
    if x.command=="prepare":
        p=freeze(m,x.settings_sha256,x.scenes);x.out.mkdir(parents=True,exist_ok=False)
        write(x.out/"plan.json",p);write(x.out/"receipt-template.json",template(p,m))
    else:review(load(x.plan),m,load(x.receipt),x.captures,x.out,x.authorized_review)
