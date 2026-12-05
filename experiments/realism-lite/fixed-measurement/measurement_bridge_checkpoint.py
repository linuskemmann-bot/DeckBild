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
PROFILE_ERRORS=frozenset({"observer_pin_unavailable","observer_profile_read_failed","observer_profile_record_invalid","observer_game_lookup_failed","observer_patch_check_failed"})

def check(ok,code):
    if not ok:raise ValueError(code)
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def profile_digest(p):return digest(json.dumps(p,sort_keys=True,allow_nan=False,separators=(",",":")))
def has_submit_gate(launch):
    # The producer uses two exact Windows environment gates; ensure the
    # host contract actually supplies both before granting a live lease.
    if type(launch) is not str:return False
    tokens=launch.split()
    return tokens[:2]==["DECKBILD_REALISM_INSPECT=1","DECKBILD_REALISM_SUBMIT_OBSERVE=1"] and sum(t.startswith("DECKBILD_REALISM_INSPECT=") for t in tokens)==1 and sum(t.startswith("DECKBILD_REALISM_SUBMIT_OBSERVE=") for t in tokens)==1

def legacy_measurement_launch(launch):
    # Only migrate the precise, previously emitted observer launch form.
    # Do not parse/rewrite arbitrary shell fragments or user-provided flags.
    prefix="DECKBILD_REALISM_INSPECT=1 "
    if type(launch) is not str or not launch.startswith(prefix) or launch.count("DECKBILD_REALISM_INSPECT")!=1 or "DECKBILD_REALISM_SUBMIT_OBSERVE" in launch:
        return None
    candidate=prefix+"DECKBILD_REALISM_SUBMIT_OBSERVE=1 "+launch[len(prefix):]
    return candidate if has_submit_gate(candidate) and len(candidate.encode())<=16384 else None

def selection(p):
    # This is the selected DeckBild profile, not a claim about the game's native backend.
    if p is None:return {"app_id":292030,"api":"unknown","scale":"stock","fg":"unknown"}
    scale=p.get("scale");fg=p.get("fg")
    return {"app_id":292030,"api":"unknown","scale":scale if scale in ("stock","auto","fsr2","fsr3","fsr4","xess","dlss","nis","native") else "unknown",
            "fg":fg if fg in ("off","xe","fsr","auto","dlss","on","fsr3","fsr4") else "unknown"}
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

def log_slice(target,started_ns,baseline=None,baseline_only=False,route=None,direct=None,live=None,identity=None):
    """Bounded prefix of a live append-only observer log. Never export raw bytes."""
    from game_observation import MAX_BYTES,reduce
    target=Path(target)
    check(target.resolve(strict=True)==target,"observation_log_unsafe")
    dfd=os.open(target,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        try:fd=os.open("DeckBildFSRObservation.log",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=dfd)
        except FileNotFoundError:
            if baseline_only:return None
            raise ValueError("observation_log_missing")
        with os.fdopen(fd,"rb") as f:
            before=os.fstat(f.fileno())
            check(stat.S_ISREG(before.st_mode) and before.st_uid==os.fstat(dfd).st_uid and before.st_nlink==1 and before.st_size<=MAX_BYTES,"observation_log_unsafe")
            ident=[before.st_dev,before.st_ino]
            if baseline_only:return {"identity":ident,"offset":before.st_size}
            check(started_ns<=before.st_mtime_ns<=time.time_ns(),"observation_log_stale")
            offset=0
            if baseline is not None:
                check(ident==baseline["identity"] and before.st_size>=baseline["offset"],"observation_log_changed")
                offset=baseline["offset"]
            partial=False
            if offset:
                f.seek(offset-1);partial=f.read(1)!=b"\n"
            f.seek(offset)
            raw=f.read(before.st_size-offset)
            after=os.fstat(f.fileno())
            latest=os.stat("DeckBildFSRObservation.log",dir_fd=dfd,follow_symlinks=False)
            check(len(raw)==before.st_size-offset and [after.st_dev,after.st_ino]==ident==[latest.st_dev,latest.st_ino] and after.st_size>=before.st_size and latest.st_size>=before.st_size,"observation_log_changed")
            if partial:raw=raw.partition(b"\n")[2]
            if not raw.endswith(b"\n"):raw=raw.rpartition(b"\n")[0]+b"\n"
            if direct is not None:
                from direct_input_parser import reduce_direct
                direct.update(reduce_direct(raw,direct["run_id"]))
            if live is not None:
                from live_readback_parser import reduce_live
                live.update(reduce_live(raw,live['run_id']))
            if identity is not None:
                from live_readback_identity import assess
                identity['witness']=assess(raw,identity['run'],identity['expected'])
            result=reduce(raw)
            if route is not None:
                from observer_route_capture import log_census
                log_census(route,raw,result)
            check(bool(result["samples"]["actual_fsr_before_dispatch"]),"observation_backend_missing")
            return result
    finally:os.close(dfd)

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
        # Distinguish read-only boundaries without leaking exception messages,
        # paths, or weakening the existing ownership checks.
        try:
            from realism_pin import ID
        except Exception:
            raise ValueError("observer_pin_unavailable") from None
        try:
            p=self.plugin._read(APP)
        except Exception:
            raise ValueError("observer_profile_read_failed") from None
        check(type(p) is dict,"observer_profile_record_invalid")
        check(p.get("phase")=="done" and p.get("files_ready") is True and p.get("scale")=="fsr3" and p.get("fg")=="off"
              and p.get("opti_version")==ID and p.get("observation_log_before") is not None
              and p.get("opti_proxy")=="dxgi.dll","profile_not_confirmed")
        check(type(p.get("launch")) is str and type(p.get("target")) is str
              and type(p.get("observation_started_ns")) is int,"observer_profile_record_invalid")
        if record:
            if record.get("launch_only") is True:
                expected=legacy_measurement_launch(p["launch"])
                check(expected is not None and digest(expected)==record.get("launch_sha")
                      and digest(p["launch"])==record.get("before_sha")
                      and profile_digest(p)==record.get("prior_sha"),"profile_changed")
            else:check(digest(p["launch"])==record.get("launch_sha"),"profile_changed")
        try:
            patcher,game,target=self.plugin._observer_game(APP)
        except Exception:
            raise ValueError("observer_game_lookup_failed") from None
        check(str(target)==p["target"],"profile_changed")
        try:
            patched=patcher._patched_as(target,ID,"dxgi.dll")
        except Exception:
            raise ValueError("observer_patch_check_failed") from None
        check(bool(patched),"profile_changed")
        return p,target
    def reconcile_replaced_profile(self,current,opts):
        # A manually completed replacement of the old measurement profile
        # supersedes its restoration obligation. Never apply or reset here.
        # Require a fully confirmed managed profile, exact Steam options,
        # unchanged original baseline and target, and actual patch ownership.
        if current.get("phase") not in ("restore_pending","restore_conflict","restore_applying","restore_prepared"):
            return False
        if type(opts) is not str or len(opts.encode())>16384 or self.runtime.processes(APP):
            return False
        try:
            from realism_pin import ID
            p=self.plugin._read(APP)
            if type(p) is not dict or p.get("phase")!="done" or p.get("files_ready") is not True:
                return False
            if p.get("launch")!=opts or p.get("scale")!="fsr3" or p.get("fg")!="off":
                return False
            if profile_digest(p) in (current.get("owned_sha"),current.get("restore_sha")):
                return False
            prior=current.get("prior")
            if type(prior) is not dict or p.get("original")!=prior.get("original") or p.get("target")!=prior.get("target"):
                return False
            if type(prior.get("launch")) is not str or digest(prior["launch"])!=current.get("before_sha"):
                return False
            version=p.get("opti_version");proxy=p.get("opti_proxy")
            if type(version) is not str or type(proxy) is not str or p.get("native_realism") or p.get("realism_auto_color"):
                return False
            if version.startswith(("realism-","telemetry-")):
                if version!=ID:return False
                self.profile()
            # Mutating locator's stopped-game guard also checks the executable.
            patcher,game,target=self.plugin._game(APP)
            if str(target)!=p.get("target") or not patcher._patched_as(target,version,proxy):
                return False
        except (ValueError,OSError,TypeError,KeyError,AttributeError,ImportError):
            return False
        # Preserve the complete old journal locally before retiring its lock.
        # Never change game files/options, delete reports, or overwrite archives.
        archive=self.settings/"superseded-measurements"
        archive.mkdir(mode=0o700,exist_ok=True);safe_dir(archive)
        check(not archive.lstat().st_mode&0o077,"unsafe_settings")
        run=current.get("run");check(type(run) is str and RUN.fullmatch(run),"unsafe_record")
        dest=archive/(run+".json")
        if dest.exists() or dest.is_symlink():
            check(read_json(dest,RESPONSE_LIMIT)==current,"profile_recovery_required")
        else:
            check(len(list(archive.iterdir()))<128,"record_limit")
            save_json(dest,current)
            check(read_json(dest,RESPONSE_LIMIT)==current,"profile_recovery_required")
        self.revoke_live_lease(current)
        self.record.unlink()
        return True
    def keep_direct(self,current,direct):
        from direct_input_schema import canonical
        canonical(direct,current["run"])
        old=current.get("direct_input_receipt")
        if old is None or (len(direct["rows"])>=len(old["rows"]) and
                direct["rows"][:len(old["rows"])]==old["rows"]):
            current["direct_input_receipt"]=direct
    def keep_live(self,current,live):
        from live_readback_schema import canonical
        canonical(live,current["run"])
        old=current.get("live_readback_receipt")
        if old is None or (len(live["rows"])>=len(old["rows"]) and live["rows"][:len(old["rows"])]==old["rows"] and live.get("admission",[])[:len(old.get("admission",[]))]==old.get("admission",[])):
            current["live_readback_receipt"]=live
    def refresh_live_lease(self,current):
        # Only the existing same-UID active Lab controller can renew. A crash
        # or lost connection leaves at most a twelve-second permit.
        if current.get("passive") or current.get("phase")!="armed":return
        from live_measurement_lease import renew
        try:
            p,target=self.profile(current)
            effective=legacy_measurement_launch(p["launch"]) if current.get("launch_only") is True else p["launch"]
            check(has_submit_gate(effective),"observer_submit_gate_missing")
            # Persist the exact local target before writing the capability.
            if current.get("lease_target")!=str(target):
                check("lease_target" not in current,"profile_changed")
                current["lease_target"]=str(target);save_json(self.record,current)
            renew(target,current["run"])
        except (ValueError,OSError,TypeError):
            # Performance and metadata remain available. No unsafe fallback.
            return
    def revoke_live_lease(self,current):
        if "lease_target" not in current:return
        from live_measurement_lease import revoke
        try:revoke(current["lease_target"],current["run"])
        except (ValueError,OSError,TypeError):pass # no renewal; TTL is final fail-safe
    def identity_checkpoint(self,current,p,target):
        # Optional for older packages; only a generated, exact package pin
        # enables the new read-only evidence. Never grants a GPU lease.
        try:
            from live_identity_pin import BUILD_REVISION,DLL_SHA256
        except ImportError:return
        from live_readback_identity import assess
        from live_module_identity import backing_file,combine
        audit={'run':current['run'],'expected':BUILD_REVISION}
        try:
            log_slice(target,max(current['started_ns'],p['observation_started_ns']),current.get('baseline'),identity=audit)
        except (ValueError,OSError,TypeError,KeyError,ImportError):pass
        witness=audit.get('witness',assess(b'',current['run'],BUILD_REVISION))
        module=backing_file(self.runtime,APP,p,target,DLL_SHA256)
        current['runtime_identity_receipt']={**combine(witness,module),'run_id':current['run']}
    def checkpoint_observation(self,current):
        # Called only by the existing fixed measurement probe. A validated
        # prefix is saved locally, never a raw log or arbitrary file.
        if current.get("passive") or current.get("phase")!="armed":return
        now=time.monotonic_ns()
        last=current.get("observation_poll_ns",0)
        if now>=last and now-last<15_000_000_000:return
        current["observation_poll_ns"]=now
        try:
            p,target=self.profile(current)
            from observer_route_schema import empty
            from observer_route_capture import process_poll
            route=process_poll(current.get("route_evidence",empty(current["run"])),self.runtime,APP,p,target)
            current["route_evidence"]=route
            self.identity_checkpoint(current,p,target)
            started=max(current["started_ns"],p["observation_started_ns"])
            from direct_input_schema import empty as empty_direct
            direct=empty_direct(current["run"])
            from live_readback_schema import empty as empty_live
            live=empty_live(current["run"])
            try:report=log_slice(target,started,current.get("baseline"),route=route,direct=direct,live=live)
            finally:
                self.keep_direct(current,direct)
                self.keep_live(current,live)
            from observation_sync import encode
            encode(report)
            old=current.get("checkpoint_report")
            if old is not None:
                # A rotated/truncated log must not silently replace a
                # previously valid prefix with a different session.
                check(all(report["sample_counts"][k]>=old["sample_counts"][k] and
                    report["samples"][k][:len(old["samples"][k])]==old["samples"][k]
                    for k in old["samples"]),"observation_log_changed")
            current["checkpoint_report"]=report
            current["observation_checkpoint_status"]="reported"
        except (ValueError,OSError,TypeError,KeyError,ImportError) as e:
            code=str(e)
            current["observation_checkpoint_status"]=code if code in {
                "observation_log_missing","observation_log_unsafe","observation_log_stale",
                "observation_log_changed","observation_backend_missing","profile_changed",
                "profile_not_confirmed"}|PROFILE_ERRORS else "observation_invalid_receipt"
        try:save_json(self.record,current)
        except (OSError,ValueError,TypeError):
            # A measurement-only checkpoint must not interrupt game polling.
            # The prior durable transaction record is unchanged on atomic write failure.
            current["observation_checkpoint_status"]="observation_journal_failed"
    def invoke(self,r):
        check(type(r) is dict and r.get("schema")==SCHEMA and type(r.get("run")) is str and RUN.fullmatch(r["run"]),"invalid_request")
        run=r["run"];op=r.get("op")
        fields={"schema","run","op"}
        if op=="prepare":fields|={"before","consent"}
        if op in ("confirm","arm","restore_plan","restore_confirm"):fields.add("options")
        check(set(r)==fields,"invalid_request")
        current=self.state()
        if op=="attach":
            check(not current,"session_busy")
            check(bool(self.runtime.processes(APP)),"game_not_observed")
            previous=self.plugin._read(APP) if self.plugin._file(APP).exists() else None
            requested=selection(previous)
            started=time.time_ns()
            try:
                p,target=self.profile()
                baseline=log_slice(target,started,baseline_only=True)
                record={"schema":SCHEMA,"run":run,"phase":"armed","started_ns":started,"seen_running":True,
                        "launch_sha":digest(p["launch"]),"live_attach":True,"baseline":baseline,"selection":requested}
            except (ValueError,OSError) as e:
                code=str(e)
                reason="observer_not_loaded" if code=="profile_not_confirmed" else "observer_profile_changed" if code=="profile_changed" else code if code in PROFILE_ERRORS else "observation_missing"
                record={"schema":SCHEMA,"run":run,"phase":"armed","started_ns":started,"seen_running":True,
                        "live_attach":True,"passive":True,"selection":requested,"observer_reason":reason}
            save_json(self.record,record)
            self.refresh_live_lease(record)
            return {"phase":"armed","selection":requested,"passive":bool(record.get("passive")),"observer_reason":record.get("observer_reason"),"route_evidence_protocol":1,"direct_input_protocol":1,"live_readback_protocol":1}
        if op=="prepare":
            before=r["before"]
            check(r["consent"] is True and (before is None or type(before) is str and len(before.encode())<=16384 and "\0" not in before),"invalid_consent")
            check(not current or current.get("run")==run,"session_busy")
            if current:
                if current.get("passive") and current.get("no_options"):
                    check(before is None and current.get("phase") in ("prepared","confirmed"),"profile_changed")
                    return {"phase":current["phase"],"launch":None,"selection":current["selection"],"passive":True,"no_options":True}
                check(type(before) is str and current.get("phase") in ("prepared","confirmed") and digest(before) in (current.get("before_sha"),current.get("launch_sha")),"profile_recovery_required")
                if current.get("passive"):
                    check(digest(before)==current["before_sha"],"profile_changed")
                    return {"phase":current["phase"],"launch":before,"selection":current["selection"],"passive":True}
                if current.get("launch_only") is True:
                    p,_=self.profile(current)
                    return {"phase":current["phase"],"launch":legacy_measurement_launch(p["launch"]),"selection":current["selection"]}
                p=self.plugin._read(APP)
                check(p.get("files_ready") is True and digest(p["launch"])==current.get("launch_sha"),"profile_changed")
                return {"phase":current["phase"],"launch":p["launch"],"selection":current.get("selection",selection(p))}
            check(not self.runtime.processes(APP),"game_running")
            from realism_pin import ID
            previous=self.plugin._read(APP) if self.plugin._file(APP).exists() else None
            requested=selection(previous)
            # Never change the selected upscaler or FG. Stock includes unmanaged/native
            # games; only an explicitly applied FSR 3.1/off profile is instrumentable
            # with this qualified observer. Other modes keep ordinary telemetry.
            if before is None:
                if requested["scale"]=="fsr3" and requested["fg"]=="off":
                    return {"phase":"needs_options","selection":requested}
                # Pure read-only observation has no Steam launch-option dependency.
                record={"schema":SCHEMA,"run":run,"phase":"prepared","borrowed":True,
                        "passive":True,"no_options":True,"selection":requested,"observer_reason":"observer_not_loaded"}
                save_json(self.record,record)
                return {"phase":"prepared","launch":None,"selection":requested,"passive":True,"no_options":True}
            if requested["scale"]!="fsr3" or requested["fg"]!="off":
                if previous is not None:
                    check(previous.get("phase")=="done" and previous.get("files_ready") is True and previous.get("launch")==before,"profile_recovery_required")
                record={"schema":SCHEMA,"run":run,"phase":"prepared","before_sha":digest(before),"launch_sha":digest(before),
                        "borrowed":True,"passive":True,"selection":requested,"observer_reason":"observer_not_loaded"}
                save_json(self.record,record)
                return {"phase":"prepared","launch":before,"selection":requested,"passive":True}
            if previous is not None:
                check(previous.get("phase")=="done" and previous.get("files_ready") is True
                      and previous.get("launch")==before,"profile_recovery_required")
                if previous.get("opti_version")==ID and previous.get("scale")=="fsr3" and previous.get("fg")=="off":
                    # Existing user-owned observer: keep its files/profile untouched.
                    # Legacy 0.3.85/86 launch options need a temporary second gate.
                    self.profile()
                    if not has_submit_gate(before):
                        launch=legacy_measurement_launch(before)
                        check(launch is not None,"profile_recovery_required")
                        patcher,game,target=self.plugin._game(APP)
                        check(str(target)==previous["target"],"profile_changed")
                        record={"schema":SCHEMA,"run":run,"phase":"prepared","before_sha":digest(before),
                                "launch_sha":digest(launch),"launch_only":True,"prior":None,
                                "prior_sha":profile_digest(previous),"selection":requested}
                        save_json(self.record,record)
                        return {"phase":"prepared","launch":launch,"selection":requested}
                    record={"schema":SCHEMA,"run":run,"phase":"prepared","before_sha":digest(before),
                            "launch_sha":digest(before),"borrowed":True,"selection":requested}
                    save_json(self.record,record)
                    return {"phase":"prepared","launch":before,"selection":requested}
                version=previous.get("opti_version")
                check(previous.get("observation_log_before") is None
                      and not previous.get("native_realism") and not previous.get("realism_auto_color")
                      and (version is None or type(version) is str and not version.startswith(("realism-","telemetry-")))
                      and type(previous.get("scale")) is str and type(previous.get("fg")) is str,
                      "profile_recovery_required")
                prior={k:previous.get(k) for k in ("scale","fg","opti_version","opti_proxy","original","launch","target")}
            else:prior=None
            record={"schema":SCHEMA,"run":run,"phase":"preparing","before_sha":digest(before),"prior":prior,
                    "prior_sha":profile_digest(previous) if previous is not None else None,"selection":requested}
            save_json(self.record,record)
            try:
                # The exact managed transaction already verifies game paths, DLL
                # ownership, external modifications and launch-option conflicts.
                p=self.plugin._apply(APP,requested["scale"],requested["fg"],before,None,ID)
                check(p.get("files_ready") is True and type(p.get("launch")) is str,"profile_prepare_failed")
                record.update(phase="prepared",launch_sha=digest(p["launch"]),owned_sha=profile_digest(p))
                save_json(self.record,record)
                return {"phase":"prepared","launch":p["launch"],"selection":requested}
            except Exception:
                record["phase"]="prepare_failed";save_json(self.record,record)
                raise ValueError("profile_prepare_failed")
        check(current.get("run")==run,"session_missing")
        if op=="confirm":
            opts=r["options"];check((opts is None and current.get("no_options") is True) or (type(opts) is str and len(opts.encode())<=16384 and digest(opts)==current.get("launch_sha")),"launch_not_confirmed")
            check(current.get("phase") in ("prepared","confirmed"),"invalid_phase")
            if current.get("passive"):
                current["phase"]="confirmed";save_json(self.record,current)
                return {"phase":"confirmed","passive":True}
            if current["phase"]=="prepared":
                p=self.plugin._read(APP)
                if p.get("phase")!="done":self.plugin._finish(APP,opts)
                self.profile(current)
                current["phase"]="confirmed";current["owned_sha"]=profile_digest(self.plugin._read(APP));save_json(self.record,current)
            return {"phase":"confirmed"}
        if op=="arm":
            check(current.get("phase") in ("confirmed","armed"),"invalid_phase")
            opts=r["options"];check((opts is None and current.get("no_options") is True) or (type(opts) is str and digest(opts)==current.get("launch_sha")),"launch_not_confirmed")
            if not current.get("passive"):self.profile(current)
            if current["phase"]=="confirmed":
                current.update(phase="armed",started_ns=time.time_ns(),seen_running=False)
                save_json(self.record,current)
            self.refresh_live_lease(current)
            return {"phase":"armed","passive":bool(current.get("passive")),"observer_reason":current.get("observer_reason"),"route_evidence_protocol":1,"direct_input_protocol":1,"live_readback_protocol":1}
        if op=="probe":
            check(current.get("phase") in ("armed","collected"),"invalid_phase")
            running=bool(self.runtime.processes(APP))
            if running and not current.get("seen_running"):
                current["seen_running"]=True;save_json(self.record,current)
            if current.get('phase')=='armed':self.refresh_live_lease(current)
            if running and current.get("seen_running"):self.checkpoint_observation(current)
            result={"running":running,"seen_running":current.get("seen_running",False)}
            if "observation_checkpoint_status" in current:
                result["observation_checkpoint_status"]=current["observation_checkpoint_status"]
            return result
        if op=="runtime_identity_snapshot":
            check(current.get('phase') in ('armed','collected'),'invalid_phase')
            # This is explicitly the last sampled in-session evidence, not
            # an assertion about a process after it has exited.
            return {'evidence':current.get('runtime_identity_receipt'),'historical':True}
        if op=="live_readback_snapshot":
            self.revoke_live_lease(current)
            check(current.get("phase") in ("armed","collected"),"invalid_phase")
            from live_readback_schema import empty,canonical
            if not current.get("passive") and current.get("seen_running"):
                live=empty(run)
                try:
                    p,target=self.profile(current)
                    log_slice(target,max(current["started_ns"],p["observation_started_ns"]),current.get("baseline"),live=live)
                except (ValueError,OSError,TypeError,KeyError,ImportError):
                    pass
                self.keep_live(current,live)
            return {"evidence":canonical(current.get("live_readback_receipt",empty(run)),run)}
        if op=="direct_input_snapshot":
            check(current.get("phase") in ("armed","collected"),"invalid_phase")
            from direct_input_schema import empty,canonical
            if not current.get("passive") and current.get("seen_running"):
                direct=empty(run)
                try:
                    p,target=self.profile(current)
                    log_slice(target,max(current["started_ns"],p["observation_started_ns"]),current.get("baseline"),direct=direct)
                except (ValueError,OSError,TypeError,KeyError,ImportError):
                    pass
                self.keep_direct(current,direct)
            return {"evidence":canonical(current.get("direct_input_receipt",empty(run)),run)}
        if op=="route_snapshot":
            check(current.get("phase") in ("armed","collected"),"invalid_phase")
            from observer_route_schema import empty,canonical
            route=canonical(current.get("route_evidence",empty(run)),run)
            if not current.get("passive") and current.get("seen_running"):
                try:
                    p,target=self.profile(current)
                    log_slice(target,max(current["started_ns"],p["observation_started_ns"]),current.get("baseline"),route=route)
                except (ValueError,OSError,TypeError,KeyError,ImportError):
                    pass
            return {"evidence":canonical(route,run)}
        if op in ("collect","snapshot"):
            if current.get("phase")=="collected":return {"report":current["report"],"observation_source":current.get("observation_final_source","final_log"),"observation_cache":"saved"}
            check(current.get("phase")=="armed" and current.get("seen_running") is True,"game_not_observed")
            if op=="collect":check(not self.runtime.processes(APP),"game_running")
            if current.get("passive"):raise ValueError(current.get("observer_reason","observer_not_loaded"))
            # Keep each failure boundary explicit, including imports and
            # profile revalidation which used to escape as bridge_failed.
            try:p,target=self.profile(current)
            except ValueError as e:
                if str(e) in ("profile_changed","profile_not_confirmed") or str(e) in PROFILE_ERRORS:raise
                raise ValueError("observer_profile_check_failed") from None
            except Exception:raise ValueError("observer_profile_check_failed") from None
            try:
                from observation_sync import encode
                from game_observation_export import capture
            except Exception:raise ValueError("observation_module_unavailable") from None
            checkpoint=current.get("checkpoint_report")
            try:
                started=max(current["started_ns"],p["observation_started_ns"])
                # Complete newline-delimited records remain valid even if the
                # last log write was interrupted or the process is still open.
                if op=="collect" and not current.get("live_attach"):
                    try:report=capture(target,started)
                    except ValueError:report=log_slice(target,started,current.get("baseline"))
                else:report=log_slice(target,started,current.get("baseline"))
                encode(report)
                if checkpoint is not None:
                    check(all(report["sample_counts"][k]>=checkpoint["sample_counts"][k] and
                        report["samples"][k][:len(checkpoint["samples"][k])]==checkpoint["samples"][k]
                        for k in checkpoint["samples"]),"observation_log_changed")
            except (ValueError,OSError,TypeError,KeyError,ImportError) as e:
                if checkpoint is None:
                    code=str(e)
                    if code in {"observation_log_missing","observation_log_unsafe","observation_log_stale","observation_log_changed","observation_backend_missing"}:raise ValueError(code)
                    if isinstance(e,OSError):raise ValueError("observation_log_unsafe")
                    raise ValueError("observation_invalid_receipt")
                # Retain exactly the previously validated sample prefix.
                # Do not fabricate completeness: the old report describes
                # its own observed sample coverage, not the entire session.
                encode(checkpoint);report=checkpoint
                current["observation_final_source"]="retained_checkpoint"
            else:current["observation_final_source"]="final_log"
            current.update(phase="collected",report=report)
            # Do not duplicate the potentially large report in the journal.
            current.pop("checkpoint_report",None)
            source=current["observation_final_source"]
            try:save_json(self.record,current)
            except (OSError,ValueError,TypeError):
                # No profile state is mutated by collection. A canonical report
                # is still useful if its optional host cache cannot be written.
                # Lab persists the receipt before releasing the profile.
                return {"report":report,"observation_source":source,"observation_cache":"write_failed"}
            return {"report":report,"observation_source":source,"observation_cache":"saved"}
        if op=="release":
            self.revoke_live_lease(current)
            # Live attach and a borrowed observer never own the productive profile.
            if current.get("live_attach") or current.get("borrowed"):
                self.record.unlink(missing_ok=True)
                return {"phase":"released"}
            # Older interrupted sessions have no trustworthy prior snapshot.
            check("prior" in current,"profile_recovery_required")
            if current["phase"] in ("preparing","prepare_failed") and not current.get("owned_sha"):
                present=self.plugin._file(APP).exists()
                unchanged=(not present and current.get("prior_sha") is None) or (present and profile_digest(self.plugin._read(APP))==current.get("prior_sha"))
                if unchanged:
                    self.record.unlink(missing_ok=True)
                    return {"phase":"released"}
                current["phase"]="restore_conflict";save_json(self.record,current)
                raise ValueError("profile_recovery_required")
            if current["phase"] not in ("restore_pending","restore_applying","restore_prepared","restore_conflict"):
                current["phase"]="restore_pending";current.pop("report",None)
                save_json(self.record,current)
            return {"phase":"restore_pending"}
        if op=="restore_plan":
            check(current.get("phase") in ("restore_pending","restore_applying","restore_prepared","restore_conflict"),"invalid_phase")
            check(not self.runtime.processes(APP),"game_running")
            opts=r["options"]
            check(type(opts) is str and len(opts.encode())<=16384,"launch_not_confirmed")
            if current.get("launch_only") is True:
                check(current["phase"] in ("restore_pending","restore_prepared"),"profile_recovery_required")
                p,_=self.profile(current)
                check(digest(opts) in (current["before_sha"],current["launch_sha"]),"profile_changed")
                current.update(phase="restore_prepared",restore_launch=p["launch"],restore_sha=profile_digest(p))
                save_json(self.record,current)
                return {"phase":"restore_prepared","launch":p["launch"]}
            if self.reconcile_replaced_profile(current,opts):
                return {"phase":"released","recovery":"verified_current_profile_preserved"}
            if current["phase"] in ("restore_applying","restore_conflict"):
                raise ValueError("profile_recovery_required")
            if current["phase"]=="restore_prepared":
                check(digest(opts) in (current.get("launch_sha"),current["before_sha"]),"profile_changed")
                check(profile_digest(self.plugin._read(APP))==current["restore_sha"],"profile_changed")
                return {"phase":"restore_prepared","launch":current["restore_launch"]}
            p=self.plugin._read(APP)
            # If Steam launch was never committed, it may still be exactly the previous value.
            check(digest(opts) in (current.get("launch_sha"),current["before_sha"]),"profile_changed")
            check(current.get("owned_sha") and profile_digest(p)==current["owned_sha"],"profile_changed")
            check(type(p.get("launch")) is str and digest(p["launch"])==current.get("launch_sha"),"profile_changed")
            current["phase"]="restore_applying";save_json(self.record,current)
            try:
                prior=current["prior"]
                if prior is None:
                    restored=self.plugin._reset(APP,p["launch"])
                    launch=restored["restore_to"]
                else:
                    restored=self.plugin._apply(APP,prior["scale"],prior["fg"],p["launch"],None,None,
                                                fixed_restore_entry=prior["opti_version"])
                    launch=restored["launch"]
                    check(all(restored.get(k)==prior[k] for k in ("scale","fg","opti_version","opti_proxy","original","target")),"profile_recovery_required")
                check(restored.get("files_ready") is True and type(launch) is str and digest(launch)==current["before_sha"],"profile_recovery_required")
                current.update(phase="restore_prepared",restore_launch=launch,restore_sha=profile_digest(self.plugin._read(APP)))
                save_json(self.record,current)
                return {"phase":"restore_prepared","launch":launch}
            except Exception:
                current["phase"]="restore_conflict";save_json(self.record,current)
                raise ValueError("profile_recovery_required")
        if op=="restore_confirm":
            check(current.get("phase")=="restore_prepared","invalid_phase")
            check(not self.runtime.processes(APP),"game_running")
            opts=r["options"]
            check(type(opts) is str and digest(opts)==current["before_sha"],"launch_not_confirmed")
            check(profile_digest(self.plugin._read(APP))==current["restore_sha"],"profile_changed")
            if current.get("launch_only") is True:
                self.profile(current)
            else:self.plugin._finish(APP,opts)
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
            codes={"invalid_request","invalid_consent","unsafe_settings","unsafe_record","record_limit","session_busy","session_missing","profile_recovery_required","profile_changed","profile_prepare_failed","profile_not_confirmed","game_running","invalid_phase","launch_not_confirmed","game_not_observed","observation_missing","observation_log_missing","observation_log_unsafe","observation_log_stale","observation_log_changed","observation_backend_missing","observation_log_incomplete","observation_log_invalid","observation_invalid_receipt","observer_not_loaded","observer_profile_changed","peer_invalid","request_limit"}
            codes.update({"observer_profile_check_failed","observation_module_unavailable","observation_journal_failed"}|PROFILE_ERRORS)
            code=str(e) if isinstance(e,ValueError) and str(e) in codes else "bridge_failed"
            # Never include exception messages, paths or stack traces.
            if code=="bridge_failed" and type(locals().get("r")) is dict:
                operation=r.get("op")
                if operation in ("collect","snapshot"):code="observation_collect_failed"
                elif operation=="probe":code="bridge_probe_failed"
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
