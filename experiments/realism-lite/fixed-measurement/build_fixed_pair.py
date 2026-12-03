"""Build the fixed-protocol pair from exact qualified releases and pinned source.
No game access or installation. Preserve unchanged DLLs, shaders, executables.
"""
import argparse,ast,copy,hashlib,json,re,stat,zipfile
from pathlib import Path,PurePosixPath
DECK_SHA="f6fd89f732c6dbebf682fea5726467270284dcc92774a67a1ac20a3ae319b20c"
LAB_SHA="60e854788f2fb8f43b9953b3f0826eed3b3e72847111152cda26a63271910d2d"
HERE=Path(__file__).resolve().parent
def check(ok,why):
    if not ok:raise ValueError(why)
def sha(x):return hashlib.sha256(x).hexdigest()
def once(s,a,b):
    check(s.count(a)==1,"unexpected pinned source anchor "+a[:80]);return s.replace(a,b)
def deck_main(s):
    s=once(s,"import decky\n","import decky\nfrom measurement_bridge import SessionBridge\n")
    s=once(s,'        self.lock = asyncio.Lock()\n        self.observation_worker = asyncio.create_task(self._observation_loop())',
'''        self.lock = asyncio.Lock()
        self.fixed_bridge = SessionBridge(self, decky.DECKY_PLUGIN_SETTINGS_DIR, runtime)
        try:
            await self.fixed_bridge.start()
        except (ValueError, OSError):
            decky.logger.warning("DeckBild: fixed measurement bridge unavailable")
        self.observation_worker = asyncio.create_task(self._observation_loop())''')
    s=once(s,'    async def _unload(self):\n        task = getattr(self, "observation_worker", None)',
'''    async def _unload(self):
        bridge = getattr(self, "fixed_bridge", None)
        if bridge:
            await bridge.stop()
        task = getattr(self, "observation_worker", None)''')
    s=once(s,'''            report = self._observation_export(appid)
            key = box.enqueue(report)''',
'''            # Lab exclusively creates new measurement reports.
            # Keep draining previously persisted standalone receipts.
            if not automatic:
                return {"upload_state": "pending", **self._observation_sync_status()}''')
    # Only the internal rollback transaction can pin an existing regular library entry.
    # Do not expose a generic version-selection RPC; ordinary apply stays unchanged.
    s,n=re.subn(r"(?m)^(    def _apply\(self, appid, scale, fg, options,[^\n]*?)\):$",r"\1, fixed_restore_entry=None):",s)
    check(n==1,"unexpected apply signature")
    select='                entry = select_opti_entry([e for e in entries if e.channel != "realism"], appid, scale, fg, telemetry_version)'
    s=once(s,select,'''                eligible = [e for e in entries if e.channel != "realism"]
                if fixed_restore_entry is not None:
                    eligible = [e for e in eligible if e.id == fixed_restore_entry]
                    if len(eligible) != 1:
                        raise ValueError("Rollback: ursprüngliche OptiScaler-Version nicht verfügbar.")
                entry = select_opti_entry(eligible, appid, scale, fg, telemetry_version)''')
    return s
def call_end(s,start):
    """Match the generated JS call, ignoring quoted parentheses."""
    depth=0;quote=None;escaped=False
    for i in range(s.index("(",start),len(s)):
        c=s[i]
        if quote:
            if escaped:escaped=False
            elif c=="\\":escaped=True
            elif c==quote:quote=None
            continue
        if c in ("'",'"',chr(96)):quote=c
        elif c=="(":depth+=1
        elif c==")":
            depth-=1
            if depth==0:return i+1
    raise ValueError("unclosed UI call")
def remove_call(s,name,anchor):
    check(s.count(anchor)==1,"missing UI anchor "+anchor)
    pos=s.index(anchor);start=s.rfind(name+"(",0,pos)
    check(start>=0,"missing UI call")
    end=call_end(s,start)
    check(pos<end,"incorrect UI call boundary")
    return s[:start]+"null"+s[end:]
def deck_ui(s):
    # Remove obsolete controls, not the normal Apply action.
    s=remove_call(s,"button",'"FSR-Diagnose ausschalten"')
    s=remove_call(s,"button",'"FSR-Bericht senden / erneut versuchen"')
    s=remove_call(s,"note",'"Private FSR-Übertragung · "')
    anchor='"Nur Witcher 3 DX12 · FSR 3.1/4 · interne und externe FG aus.'
    pos=s.index(anchor)
    start=s.rfind('id !== "292030"',0,pos)
    note=s.rfind("note(",start,pos)
    check(start>=0 and note>start,"diagnosis hint boundary")
    end=call_end(s,note)
    s=s[:start]+"null"+s[end:]
    check(all(x not in s for x in ("FSR-Diagnose aktivieren","FSR-Diagnose ausschalten","FSR-Bericht senden / erneut versuchen","Private FSR-Übertragung")),"obsolete controls remain")
    return s
def lab_ui(s,lab):
    a=s.index("function Content() {");b=s.index("var index = definePlugin",a)
    return s[:a]+(lab/"fixed-ui.js").read_text()+"\n"+s[b:]
def manifest(raw,old,new):
    d=json.loads(raw)
    if "version" not in d:return raw
    check(d["version"]==old,"old version")
    d["version"]=new
    return (json.dumps(d,indent=2)+"\n").encode()
def entries(z,prefix):
    seen={};total=0
    for i in z.infolist():
        p=PurePosixPath(i.filename)
        check(p.parts and p.parts[0]==prefix and not p.is_absolute() and ".." not in p.parts
              and "\\" not in i.filename and not stat.S_ISLNK(i.external_attr>>16) and i.filename not in seen,"unsafe zip")
        total+=i.file_size;check(total<=256*1024**2 and len(seen)<20000,"zip limit")
        seen[i.filename]=i
    check(z.testzip() is None,"zip CRC");return seen
def pack(base,out,prefix,changes,add):
    with zipfile.ZipFile(base) as old:
        original=entries(old,prefix);check(set(changes)<=set(original) and not set(add)&set(original),"unexpected paths")
        changes={k:v for k,v in changes.items() if old.read(k)!=v}
        with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for n,i in original.items():z.writestr(copy.copy(i),changes.get(n,old.read(i)))
            for n,data in add.items():
                info=zipfile.ZipInfo(n,(2024,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16
                z.writestr(info,data)
        with zipfile.ZipFile(out) as z:
            check(set(entries(z,prefix))==set(original)|set(add),"zip paths")
            check({n for n in original if z.read(n)!=old.read(n)}==set(changes),"unexpected changes")
            check(all(z.getinfo(n).external_attr==i.external_attr for n,i in original.items()),"permissions")
            for n in z.namelist():
                if n.endswith(".py"):ast.parse(z.read(n).decode("utf-8-sig"))
            z.extractall(out.parent/"fixture")
def build(deck,lab_base,lab_source,out):
    check(sha(deck.read_bytes())==DECK_SHA and sha(lab_base.read_bytes())==LAB_SHA,"base hashes")
    out.mkdir(parents=True,exist_ok=False)
    with zipfile.ZipFile(deck) as z:
        prefix="DeckBild/"
        changes={prefix+"main.py":deck_main(z.read(prefix+"main.py").decode()).encode(),
                 prefix+"package.json":manifest(z.read(prefix+"package.json"),"0.3.76","0.3.78"),
                 prefix+"dist/index.js":deck_ui(z.read(prefix+"dist/index.js").decode()).encode()}
    pack(deck,out/"DeckBild-0.3.78.zip","DeckBild",changes,
         {"DeckBild/py_modules/measurement_bridge.py":(HERE/"measurement_bridge.py").read_bytes(),
          "DeckBild/py_modules/native_protocol.py":(HERE/"native_protocol.py").read_bytes()})
    with zipfile.ZipFile(lab_base) as z:
        prefix="DeckBild Lab/"
        changes={prefix+"main.py":(lab_source/"main.py").read_bytes(),
                 prefix+"dist/index.js":lab_ui(z.read(prefix+"dist/index.js").decode(),lab_source).encode(),
                 prefix+"worker.py":(lab_source/"worker.py").read_bytes(),
                 prefix+"worker_lifecycle.py":(lab_source/"worker_lifecycle.py").read_bytes()}
        for name in ("plugin.json","package.json"):changes[prefix+name]=manifest(z.read(prefix+name),"0.4.29","0.4.31")
    added={prefix+n:(lab_source/n).read_bytes() for n in ("fixed_measurement.py","fixed_report.py","observation_sync.py","game_observation.py","native_route.py")}
    pack(lab_base,out/"DeckBild-Lab-0.4.31.zip","DeckBild Lab",changes,added)
    (out/"SHA256SUMS").write_text("".join(sha(p.read_bytes())+"  "+p.name+"\n" for p in sorted(out.glob("*.zip"))))
    print("Fixed protocol pair built; not device-qualified or released")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for arg in ("deck","lab_base","lab_source","out"):p.add_argument(arg,type=Path)
    a=p.parse_args();build(a.deck,a.lab_base,a.lab_source,a.out)
