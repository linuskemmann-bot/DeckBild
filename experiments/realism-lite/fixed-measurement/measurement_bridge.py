"""Fixed Lab protocol, local same-UID IPC to existing DeckBild profile operations.
No generic RPC, shell, credentials, public network, or active rendering.
"""
import asyncio, hashlib, json, os, re, socket, stat, struct, tempfile, time
from pathlib import Path
APP="292030"
SCHEMA=1
REQUEST_LIMIT=32768
RESPONSE_LIMIT=1024*1024
RUN=re.compile(r"[0-9a-f]{32}")

def check(ok,code):
    if not ok:raise ValueError(code)
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def unique(pairs):
    out={}
    for k,v in pairs:
        check(k not in out,"invalid_request");out[k]=v
    return out
def safe_dir(path):
    s=path.lstat()
    check(stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and not s.st_mode&0o022,"unsafe_settings")
def read_json(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        check(stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and st.st_nlink==1 and not st.st_mode&0o077 and st.st_size<=limit,"unsafe_record")
        raw=f.read(limit+1);check(len(raw)==st.st_size,"invalid_record")
        return json.loads(raw,object_pairs_hook=unique)
def save_json(path,value):
    raw=json.dumps(value,allow_nan=False,separators=(",",":")).encode()
    check(len(raw)<=RESPONSE_LIMIT,"record_limit")
    fd,name=tempfile.mkstemp(prefix=".fixed-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    finally:Path(name).unlink(missing_ok=True)

class SessionBridge:
    def __init__(self,plugin,settings,runtime):
        self.plugin=plugin;self.settings=Path(settings);self.runtime=runtime
        self.path=self.settings/"fixed-measurement.sock";self.record=self.settings/"fixed-measurement.json"
        self.server=None;self.identity=None
    def state(self):
        safe_dir(self.settings)
        try:return read_json(self.record,RESPONSE_LIMIT)
        except FileNotFoundError:return {}
    def active(self):
        try:return bool(self.state())
        except (OSError,ValueError,TypeError):return True # fail closed
    def profile(self,record=None):
        from realism_pin import ID
        p=self.plugin._read(APP)
        check(p.get("phase")=="done" and p.get("files_ready") is True and p.get("scale")=="fsr3" and p.get("fg")=="off"
              and p.get("opti_version")==ID and p.get("observation_log_before") is not None
              and p.get("opti_proxy")=="dxgi.dll","profile_not_confirmed")
        patcher,game,target=self.plugin._game(APP)
        check(str(target)==p.get("target") and patcher._patched_as(target,ID,"dxgi.dll"),"profile_changed")
        if record:check(digest(p["launch"])==record.get("launch_sha"),"profile_changed")
        return p,target
    def invoke(self,r):
        check(type(r) is dict and r.get("schema")==SCHEMA and type(r.get("run")) is str and RUN.fullmatch(r["run"]),"invalid_request")
        run=r["run"];op=r.get("op")
        fields={"schema","run","op"}
        if op=="prepare":fields|={"before","consent"}
        if op in ("confirm","arm"):fields.add("options")
        check(set(r)==fields,"invalid_request")
        current=self.state()
        if op=="prepare":
            before=r["before"]
            check(r["consent"] is True and type(before) is str and len(before.encode())<=16384 and "\0" not in before,"invalid_consent")
            check(not current or current.get("run")==run,"session_busy")
            if current:
                check(current.get("phase") in ("prepared","confirmed") and digest(before) in (current.get("before_sha"),current.get("launch_sha")),"profile_recovery_required")
                p=self.plugin._read(APP)
                check(p.get("files_ready") is True and digest(p["launch"])==current.get("launch_sha"),"profile_changed")
                return {"phase":current["phase"],"launch":p["launch"]}
            check(not self.runtime.processes(APP),"game_running")
            record={"schema":SCHEMA,"run":run,"phase":"preparing","before_sha":digest(before)}
            save_json(self.record,record)
            from realism_pin import ID
            try:
                # The exact managed transaction already verifies game paths, DLL
                # ownership, external modifications and launch-option conflicts.
                p=self.plugin._apply(APP,"fsr3","off",before,None,ID)
                check(p.get("files_ready") is True and type(p.get("launch")) is str,"profile_prepare_failed")
                record.update(phase="prepared",launch_sha=digest(p["launch"]))
                save_json(self.record,record)
                return {"phase":"prepared","launch":p["launch"]}
            except Exception:
                record["phase"]="prepare_failed";save_json(self.record,record)
                raise ValueError("profile_prepare_failed")
        check(current.get("run")==run,"session_missing")
        if op=="confirm":
            opts=r["options"];check(type(opts) is str and len(opts.encode())<=16384 and digest(opts)==current.get("launch_sha"),"launch_not_confirmed")
            check(current.get("phase") in ("prepared","confirmed"),"invalid_phase")
            if current["phase"]=="prepared":
                p=self.plugin._read(APP)
                if p.get("phase")!="done":self.plugin._finish(APP,opts)
                self.profile(current)
                current["phase"]="confirmed";save_json(self.record,current)
            return {"phase":"confirmed"}
        if op=="arm":
            check(current.get("phase") in ("confirmed","armed"),"invalid_phase")
            opts=r["options"];check(type(opts) is str and digest(opts)==current.get("launch_sha"),"launch_not_confirmed")
            self.profile(current)
            if current["phase"]=="confirmed":
                current.update(phase="armed",started_ns=time.time_ns(),seen_running=False)
                save_json(self.record,current)
            return {"phase":"armed"}
        if op=="probe":
            check(current.get("phase") in ("armed","collected"),"invalid_phase")
            running=bool(self.runtime.processes(APP))
            if running and not current.get("seen_running"):
                current["seen_running"]=True;save_json(self.record,current)
            return {"running":running,"seen_running":current.get("seen_running",False)}
        if op=="collect":
            if current.get("phase")=="collected":return {"report":current["report"]}
            check(current.get("phase")=="armed" and current.get("seen_running") is True,"game_not_observed")
            check(not self.runtime.processes(APP),"game_running")
            p,target=self.profile(current) # also positively enforces fully stopped
            from game_observation_export import capture
            try:report=capture(target,max(current["started_ns"],p["observation_started_ns"]))
            except (OSError,ValueError):raise ValueError("observation_missing")
            from observation_sync import encode
            encode(report) # exact upload allowlist; never export raw log
            current.update(phase="collected",report=report)
            save_json(self.record,current)
            return {"report":report}
        if op=="release":
            # Keep normal DeckBild rollback available. Do not force-close or
            # reset a game, or touch Steam options outside the standard UI path.
            p=self.plugin._read(APP)
            if p.get("observation_log_before") is not None and type(p.get("launch")) is str and digest(p["launch"])==current.get("launch_sha"):
                p["fixed_measurement_managed"]=True
                save_json(self.plugin._file(APP),p)
            self.record.unlink(missing_ok=True)
            return {"phase":"released"}
        raise ValueError("invalid_request")
    async def handle(self,reader,writer):
        try:
            sock=writer.get_extra_info("socket")
            check(sock is not None,"peer_invalid")
            _,uid,_=struct.unpack("3i",sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,struct.calcsize("3i")))
            check(uid==os.geteuid(),"peer_invalid")
            raw=await asyncio.wait_for(reader.readline(),10)
            check(0<len(raw)<=REQUEST_LIMIT and raw.endswith(b"\n"),"request_limit")
            r=json.loads(raw,object_pairs_hook=unique)
            result=await self.plugin._run(self.invoke,r)
            body={"ok":True,"result":result}
        except Exception as e:
            codes={"invalid_request","invalid_consent","unsafe_settings","unsafe_record","record_limit","session_busy","session_missing","profile_recovery_required","profile_changed","profile_prepare_failed","profile_not_confirmed","game_running","invalid_phase","launch_not_confirmed","game_not_observed","observation_missing","peer_invalid","request_limit"}
            code=str(e) if isinstance(e,ValueError) and str(e) in codes else "bridge_failed"
            body={"ok":False,"error":code}
        try:
            raw=json.dumps(body,allow_nan=False,separators=(",",":")).encode()
            if len(raw)>RESPONSE_LIMIT:raw=b'{"ok":false,"error":"response_limit"}'
            writer.write(raw+b"\n");await writer.drain()
        except (OSError,ConnectionError):pass
        finally:
            writer.close()
            try:await writer.wait_closed()
            except (OSError,ConnectionError):pass
    async def start(self):
        self.settings.mkdir(parents=True,exist_ok=True)
        safe_dir(self.settings)
        if self.path.exists() or self.path.is_symlink():
            st=self.path.lstat()
            check(stat.S_ISSOCK(st.st_mode) and st.st_uid==os.geteuid(),"unsafe_socket")
            try:
                _,writer=await asyncio.wait_for(asyncio.open_unix_connection(str(self.path)),1)
            except ConnectionRefusedError:self.path.unlink()
            else:
                writer.close();await writer.wait_closed();raise ValueError("bridge_running")
        self.server=await asyncio.start_unix_server(self.handle,str(self.path),limit=REQUEST_LIMIT+1)
        os.chmod(self.path,0o600)
        st=self.path.lstat();self.identity=(st.st_dev,st.st_ino)
    async def stop(self):
        if self.server:self.server.close();await self.server.wait_closed();self.server=None
        try:
            st=self.path.lstat()
            if (st.st_dev,st.st_ino)==self.identity:self.path.unlink()
        except FileNotFoundError:pass
