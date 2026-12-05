"""Run the actual packaged Host and Lab controller concurrently with real Wine FSR.
No replay, no fabricated native receipt or direct descriptor. Hardware and
performance benchmark payloads and Steam discovery remain fixture doubles.
"""
import asyncio,configparser,hashlib,json,os,shutil,sys,time,unittest
from pathlib import Path
from types import SimpleNamespace
from live_identity_pin import BUILD_REVISION,DLL_SHA256
lab=Path(sys.argv.pop(2)).resolve()
lab_tests=Path(sys.argv.pop(2)).resolve()
support=Path(sys.argv.pop(2)).resolve()
from test_checkpoint_bridge import FixedBridgeTests,RUN,main
from live_measurement_lease import NAME,PAT
from live_readback_parser import reduce_live
from live_readback_identity import assess
from live_module_identity import backing_file
CLIENT=r'''
import asyncio,json,sys,time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import fixed_measurement as fm
from fixed_report import encode
from test_fixed_measurement import Plugin,hardware,fsr
async def exercise():
    root=Path(sys.argv[1]);before=sys.argv[2];target=Path(sys.argv[3])
    c=fm.FixedMeasurement(Plugin(),root/"DeckBild Lab",root/"runtime","deck")
    original=c.bridge.request;ops=[];probes=0;running=asyncio.Event();first_running=None
    async def request(run,op,**kw):
        nonlocal probes,first_running
        ops.append(op)
        result=await original(run,op,**kw)
        if op=="probe":
            probes+=1
            if result.get("running"):
                if first_running is None:first_running=time.monotonic()
                running.set()
            else:running.clear()
            if (root/"native-failed").exists():c.stop_requested=True
            elif (root/"native-ready").exists() and first_running is not None and time.monotonic()-first_running>=125:
                c.stop_requested=True
        return result
    c.bridge.request=request
    async def benchmark(name,kind,validator):
        # Simulated benchmark payloads, real canonical validators.
        c.slot(name,"passed","ok",validator(hardware() if name=="hardware" else fsr()))
    real_sleep=asyncio.sleep
    async def collector():
        # Explicit fixture telemetry, delivered through the real Store over
        # a real >=120 second session. It is not physical hardware evidence.
        await running.wait()
        while True:
            if running.is_set():
                c.store.focus(292030)
                c.store.ingest({"kind":"sample","app":292030,"ms":[20,22,18,24,16]})
                c.store.ingest({"kind":"hardware","app":292030,"metrics":{"gpu_busy_pct":75,"vram_total_mib":1024,"gtt_used_mib":2048}})
                c.store.checkpoint()
            await real_sleep(2)
    with patch.object(fm.uuid,"uuid4",return_value=SimpleNamespace(hex="a"*32)),patch.object(fm.Hardware,"sample",return_value={"gpu_busy_pct":0.0}),patch.object(c,"measure_benchmark",benchmark),patch.object(c,"collector",collector):
        p=await c.begin(before);assert p["phase"]=="prepared",p
        launch=p["launch"];assert launch.startswith("DECKBILD_REALISM_INSPECT=1 DECKBILD_REALISM_SUBMIT_OBSERVE=1 ")
        await c.confirm(launch)
        await asyncio.wait_for(c.task,255)
    assert c.phase=="finished",(c.phase,c.error,c.report)
    assert len(c.box.pending())==1
    raw=c.box.pending()[0].read_bytes();report=json.loads(raw)
    assert encode(report)==raw and c.box.enqueue(c.report)==c.receipt
    assert b"/do/not/export" not in raw and not report["execution"] and not report["runtime_approved"]
    assert report["stages"]["environment"]["data"]["lab_version"]=="0.4.56"
    assert all(report["summary"][k]=="passed" for k in ("environment","hardware","fsr"))
    g=report["stages"]["gameplay"];d=g.get("data") or {};a=d.get("input_acceptance")
    print("LIVE_REPORT "+json.dumps({"summary":report["summary"],"reason":g.get("reason"),"duration_s":d.get("duration_s"),"performance_status":d.get("performance_status"),"segment_samples":[x.get("sample_count") for x in d.get("segments",[])],"fixture_telemetry":True,"input_acceptance":a,"identity":d.get("runtime_identity"),"direct_status":d.get("direct_input_status"),"observation_status":d.get("observation_status"),"ops":ops}),flush=True)
    assert a is not None,"LAB did not produce input acceptance"
    assert d["duration_s"]>=120 and d["performance_status"]=="passed",(d["duration_s"],d["performance_status"])
    assert d["direct_input_status"]=="reported",d
    assert not a["complete"] and g["status"]=="partial",(a,g["reason"])
    identity=d["runtime_identity"]
    assert identity["run_id"]==report["run_id"] and identity["corroborated"] is True,identity
    assert not identity["loaded_bytes_verified"] and not identity["runtime_approved"]
    assert b"/proc/" not in raw and b"dxgi.dll" not in raw
    assert a["readbacks"]==0 and a["sample_count"]==0
    e=d["live_readback_evidence"]
    assert e["rows"]==[] and e["malformed"]==0
    assert len(e["admission"])>=3 and all(r["code"]==5 and r["lease_bound"] for r in e["admission"])
    rejected=e["texture_rejections"]
    assert len(rejected)>=3 and all(r["code"]==5 and r["motion"]["native_flags"]==32 and r["motion"]["native_mips"]==1 and r["motion"]["ffx_mips"]==1 and r["gates"]["same_device"]==1 and r["gates"]["region_valid"]==1 for r in rejected)
    print("DIAGNOSTIC_REPORT "+json.dumps({"rows":len(e["rows"]),"rejections":rejected,"summary":report["summary"]}),flush=True)
    # In production the user can stop with the game open; the fixture closes
    # the simulated game after release before restoring the options.
    for _ in range(300):
        if (root/"native-exited").exists():break
        await real_sleep(.1)
    assert (root/"native-exited").exists()
    r=await c.restore(launch)
    assert r.get("phase")=="restore_prepared" and r["launch"]==before,r
    r=await c.restore(before,confirm=True);assert r["phase"]=="released" and not c.release_pending,r
    assert all(x in ops for x in ("prepare","confirm","arm","probe","live_readback_snapshot","direct_input_snapshot","runtime_identity_snapshot","release","restore_plan","restore_confirm"))
    print(json.dumps({"fixture_only":True,"mode":"concurrent_native","summary":report["summary"],"input_acceptance":a,"runtime_identity":identity,"queue_entries":len(c.box.pending()),"restored":True,"ops":ops}))
asyncio.run(exercise())
'''
class Concurrent(FixedBridgeTests):
    def test_native_socket_pair(self):
        async def run():
            self.plugin.lock=asyncio.Lock()
            # Provision support files and configuration BEFORE activating the
            # actual packaged profile. Its ownership checks stay in force.
            from realism_pin import ID
            from test_observation_package import library
            version=self.patcher.library.version_dir(ID)/library.FILES_DIRNAME
            ini=version/"OptiScaler.ini"
            # Preserve the exact existing INI syntax/comments. The packaged
            # FSR4 capability check depends on the original template tokens.
            import re
            original_ini=ini.read_bytes()
            updated=original_ini
            for sec,vals in {"Inputs":{"EnableFfxInputs":"true","UseFfxInputs":"false","EnableHotSwapping":"true"},
                "FrameGen":{"Enabled":"false"},"Hotfix":{"CheckForUpdate":"false"}}.items():
                header=re.compile(rb"(?m)^\["+sec.encode()+rb"\][ \t]*\r?$")
                matches=list(header.finditer(updated))
                assert len(matches)<=1,sec
                if not matches:
                    updated+=b"\n["+sec.encode()+b"]\n"
                    matches=list(header.finditer(updated))
                begin=updated.index(b"\n",matches[0].end())+1
                end_match=re.search(rb"(?m)^\[",updated[begin:])
                end=begin+end_match.start() if end_match else len(updated)
                section=updated[begin:end]
                for key,value in vals.items():
                    pat=re.compile(rb"(?m)^([ \t]*"+key.encode()+rb"[ \t]*=[ \t]*)[^\r\n]*")
                    assert len(list(pat.finditer(section)))<=1,key
                    if pat.search(section):
                        section=pat.sub(lambda m:m[1]+value.encode(),section)
                    else:
                        section+=b"\n"+key.encode()+b"="+value.encode()+b"\n"
                updated=updated[:begin]+section+updated[end:]
            # Do not silently change unrelated capability settings.
            for line in original_ini.splitlines():
                if b"Fsr4ForceEnableInt8" in line:assert line in updated.splitlines()
            ini.write_bytes(updated)
            # The disposable transition fixture includes a mock provider.
            # Provision the pinned real SDK provider at its managed source
            # BEFORE the installer runs. Never replace an active owned link.
            provider_name="amd_fidelityfx_upscaler_dx12.dll"
            source=support/provider_name
            assert source.is_file()
            candidates=list(version.rglob(provider_name))
            print("MANAGED_PROVIDER_SOURCES",json.dumps([{"relative":str(x.relative_to(version)),"size":x.stat().st_size,"symlink":x.is_symlink()} for x in candidates]),flush=True)
            assert len(candidates)==1 and candidates[0].is_file() and not candidates[0].is_symlink(),"managed provider source not uniquely identified"
            shutil.copyfile(source,candidates[0])
            assert hashlib.sha256(source.read_bytes()).digest()==hashlib.sha256(candidates[0].read_bytes()).digest()
            for path in support.iterdir():
                if path.is_file():
                    dest=self.target/path.name
                    assert not dest.exists(),path.name
                    shutil.copyfile(path,dest)
            before=self.activate("fsr3",self.original)["launch"]
            old=self.plugin._read(self.appid)
            old["launch"]=old["launch"].replace("DECKBILD_REALISM_SUBMIT_OBSERVE=1 ","")
            self.profile.write_text(json.dumps(old));before=old["launch"]
            original=self.plugin._read(self.appid)
            proxy=self.target/"dxgi.dll"
            assert proxy.is_symlink() and hashlib.sha256(proxy.read_bytes()).hexdigest()==DLL_SHA256
            log=self.target/"DeckBildFSRObservation.log"
            assert not log.exists()
            # Inspect the effective installed config, not the source template.
            effective=configparser.RawConfigParser(interpolation=None);effective.optionxform=str
            effective.read_string((self.target/"OptiScaler.ini").read_text(encoding="utf-8-sig"))
            keys={"Inputs":("EnableFfxInputs","UseFfxInputs","EnableHotSwapping"),
                  "FrameGen":("Enabled",),"Hotfix":("CheckForUpdate",),
                  "Log":("LogToFile","LogLevel","SingleFile","LogFileName")}
            print("EFFECTIVE_CONFIG",json.dumps({sec:{k:effective.get(sec,k,fallback=None) for k in ks} for sec,ks in keys.items()}),flush=True)
            support_ok={p.name:(self.target/p.name).is_file() and hashlib.sha256((self.target/p.name).read_bytes()).digest()==hashlib.sha256(p.read_bytes()).digest() for p in support.iterdir() if p.is_file()}
            print("SUPPORT_FILE_MATCHES",json.dumps(support_ok),flush=True)
            assert all(support_ok.values()),"managed profile changed fixture support files"
            def ticks(path):return int((path/"stat").read_text().rsplit(")",1)[1].split()[19])
            def matches(path,app):
                try:return b"SteamAppId="+app.encode() in (path/"environ").read_bytes().split(b"\0")
                except OSError:return False
            def samples():
                out={}
                for path in Path("/proc").iterdir():
                    if not path.name.isdecimal():continue
                    try:
                        if not matches(path,"292030"):continue
                        if b"production-dispatch.exe" not in (path/"cmdline").read_bytes():continue
                        out[int(path.name)]=(path,ticks(path),None,{"dx12"})
                    except (OSError,ValueError,IndexError):continue
                return out
            self.bridge.runtime=SimpleNamespace(processes=lambda app:list(samples()),snapshot=lambda *a:samples(),
                owned_proxy=main.runtime.owned_proxy,start_ticks=ticks,matches_app=matches,mapped_pids=main.runtime.mapped_pids)
            invoke=self.bridge.invoke;native=None;reader=None;ready=False;ready_at=None;seen_rounds=0
            from collections import deque
            native_tail=deque(maxlen=32);probe_count=0
            async def monitor():
                nonlocal ready,ready_at,seen_rounds
                while True:
                    line=await native.stdout.readline()
                    if not line:break
                    line=line.rstrip(b"\r\n")
                    native_tail.append(line[:512].decode("utf-8","replace"))
                    if line.startswith(b"PRODUCTION_"):
                        print(line.decode("ascii","replace"),flush=True)
                    if line.startswith(b"PRODUCTION_DISPATCH_COMPLETE "):seen_rounds+=1
                    if line==b"PRODUCTION_READY_FOR_IDENTITY":ready=True;ready_at=time.monotonic()
            def wrapped(req):
                nonlocal native,reader,probe_count
                op=req["op"]
                result=invoke(req)
                if op=="probe":
                    probe_count+=1
                    state=self.bridge.state()
                    identity=state.get("runtime_identity_receipt") or {}
                    live=state.get("live_readback_receipt") or {}
                    if probe_count%5==1 or ready:
                        print("HOST_PROBE",json.dumps({"number":probe_count,"running":result.get("running"),"seen_running":result.get("seen_running"),"checkpoint":result.get("observation_checkpoint_status"),"readbacks":len(live.get("rows",[])),"identity":identity.get("corroborated")}),flush=True)
                    # Finish independently of measured values. Allow a full
                    # 15-second checkpoint interval after actual native completion.
                    # Acceptance is tested only on the resulting report.
                    if ready and ready_at is not None and time.monotonic()-ready_at>=16:
                        (self.home/"native-ready").write_text("ready")
                return result
            # Actual arm/lease and probe run through unchanged production RPC.
            # Launch asynchronously only after host-created lease appears.
            async def launch_native():
                nonlocal native,reader
                marker=self.target/NAME
                for _ in range(600):
                    if marker.exists():break
                    await asyncio.sleep(.1)
                assert PAT.fullmatch(marker.read_bytes())[1]==RUN.encode()
                env={**os.environ,"SteamAppId":"292030","DECKBILD_REALISM_INSPECT":"1","DECKBILD_REALISM_SUBMIT_OBSERVE":"1",
                    "WINEDLLOVERRIDES":"d3d12,d3d12core,dxgi=n","WINEDEBUG":"-all"}
                native=await asyncio.create_subprocess_exec("/usr/lib/wine/wine64","production-dispatch.exe","amd_fidelityfx_loader_dx12.dll","output",
                    cwd=self.target,env=env,stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT)
                reader=asyncio.create_task(monitor())
                # Keep actual native process mapped until the host revokes the
                # lease at snapshot/release. Wait for release phase before exit.
                for _ in range(2800):
                    state=self.bridge.state() if self.bridge.active() else {}
                    if state.get("phase") in ("restore_pending","released") or (ready and not self.bridge.active()):break
                    if native.returncode is not None:break
                    await asyncio.sleep(.1)
                if native.returncode is None:
                    native.stdin.write(b"quit\n");await native.stdin.drain()
                    assert await asyncio.wait_for(native.wait(),30)==0
                await reader
                if native.returncode!=0 or not ready or seen_rounds!=4:
                    print("NATIVE_FAILURE",json.dumps({"exit":native.returncode,"ready":ready,"rounds":seen_rounds,"tail":list(native_tail)}),flush=True)
                    (self.home/"native-failed").write_text("failed")
                (self.home/"native-exited").write_text("exited")
            self.bridge.invoke=wrapped
            await self.bridge.start()
            launch=asyncio.create_task(launch_native())
            try:
                proc=await asyncio.create_subprocess_exec(sys.executable,"-c",CLIENT,str(self.home),before,str(self.target),cwd=lab,
                    env={**os.environ,"PYTHONPATH":os.pathsep.join((str(lab),str(lab_tests)))},
                    stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
                try:out,err=await asyncio.wait_for(proc.communicate(),300)
                finally:
                    if proc.returncode is None:proc.kill();await proc.wait()
                print(out.decode()[-15000:],flush=True)
                if proc.returncode!=0:
                    print("NATIVE_TAIL",json.dumps(list(native_tail)),flush=True)
                    if log.exists():
                        raw=log.read_bytes()[:16*1024*1024]
                        print("NATIVE_DIAGNOSTICS",json.dumps({"readbacks":reduce_live(raw,RUN),"identity":assess(raw,RUN,BUILD_REVISION),"provider_lines":[x[:512].decode("utf-8","replace") for x in raw.splitlines() if b"DeckBild Realism native provider version:" in x][:8]}),flush=True)
                self.assertEqual(proc.returncode,0,err.decode()[-10000:])
                await asyncio.wait_for(launch,40)
                self.assertEqual(seen_rounds,4)
                self.assertFalse(self.bridge.active());self.assertFalse((self.target/NAME).exists())
                self.assertEqual(self.plugin._read(self.appid),original)
                raw=log.read_bytes();evidence=reduce_live(raw,RUN)
                self.assertEqual(len(evidence["rows"]),0);self.assertEqual(evidence["malformed"],0);self.assertGreaterEqual(len(evidence["texture_rejections"]),3)
                self.assertTrue(assess(raw,RUN,BUILD_REVISION)["matched"])
                print("PASS concurrent actual rejected native resource, Host lease, Lab socket, diagnostic report, outbox and restore",flush=True)
            finally:
                launch.cancel()
                if native is not None and native.returncode is None:native.kill();await native.wait()
                await asyncio.gather(launch,return_exceptions=True)
                if reader is not None:await asyncio.gather(reader,return_exceptions=True)
                for path in self.target.glob("output-*.bin"):path.unlink()
                await self.bridge.stop()
        asyncio.run(run())
if __name__=="__main__":
    r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([Concurrent("test_native_socket_pair")]))
    sys.exit(not r.wasSuccessful())
