"""Exact host + Lab controller + report/outbox + recovery, no external upload.
Replay three unmodified native full-production FFX Wine/VKD3D readbacks and the actual native build witness. Other gameplay, process attribution and benchmark evidence remain simulated; packaged DLL backing-file mapping is real. Not concurrent runtime acceptance or physical Steam Deck validation.
"""
import asyncio,json,mmap,os,sys,unittest
from types import SimpleNamespace
from live_identity_pin import BUILD_REVISION,DLL_SHA256
from live_readback_identity import MARKER
from pathlib import Path
lab=Path(sys.argv.pop(2)).resolve()
lab_tests=Path(sys.argv.pop(2)).resolve()
fixture=Path(sys.argv.pop(2)).read_text().splitlines()
from test_checkpoint_bridge import FixedBridgeTests,RUN
from test_live_readback import LINE,C
from test_direct_inputs import LINE as DIRECT
from live_measurement_lease import NAME,PAT
from measurement_bridge import has_submit_gate
# These are original native lines from the full production FFX Wine process.
# Replaying into a fresh host session is not concurrent live game acceptance.
READS=[x.encode() for x in fixture if "DeckBild Realism live readback: stage=live_depth_motion " in x]
ALL_ADM=[x.encode() for x in fixture if "DeckBild Realism live admission: stage=live_readback_admission " in x]
ADM=[x for x in ALL_ADM if b" code=23 " in x]
WITNESSES=[x.encode() for x in fixture if MARKER in x.encode()]
assert len(READS)==len(ADM)==3 and len(ALL_ADM)==4 and b" code=6 " in ALL_ADM[-1]
assert len(WITNESSES)==1 and f"build={BUILD_REVISION}".encode() in WITNESSES[0]
assert f"run={RUN}".encode() in WITNESSES[0]
from live_readback_parser import reduce_live
receipt=reduce_live(b"\n".join(ALL_ADM+READS),RUN)
assert receipt["malformed"]==0 and len(receipt["rows"])==3
assert [r["counters"][4] for r in receipt["rows"]]==[6291328,8388480,10485632]
assert len({r["generation"] for r in receipt["rows"]})==3
assert all(r["counters"][3]==256 for r in receipt["rows"])
DIRECT=DIRECT.replace(b"depth_fmt=13",b"depth_fmt=28").replace(b"motion_fmt=21",b"motion_fmt=18").replace(b"853,-533",b"853,533").replace(b"camera_far=null",b"camera_far=6500")
CLIENT=r'''
import asyncio,json,sys,time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import fixed_measurement as fm
from fixed_report import encode
from test_fixed_measurement import Plugin,hardware,fsr
async def exercise():
    root=Path(sys.argv[1]);before=sys.argv[2];mode=sys.argv[3];expected=mode=="complete";gpu_complete=mode!="single"
    c=fm.FixedMeasurement(Plugin(),root/"DeckBild Lab",root/"runtime","deck")
    original=c.bridge.request;ops=[];probes=0
    async def request(run,op,**kw):
        nonlocal probes
        ops.append(op)
        result=await original(run,op,**kw)
        if op=="probe":
            probes+=1
            if probes>=5:c.stop_requested=True
        return result
    c.bridge.request=request
    async def benchmark(name,kind,validator):
        # Simulated benchmark payloads, real canonical validators.
        c.slot(name,"passed","ok",validator(hardware() if name=="hardware" else fsr()))
    real_sleep=asyncio.sleep
    async def instant(_):await real_sleep(0)
    async def collector():
        c.store.focus(292030)
        c.store.ingest({"kind":"sample","app":292030,"ms":[20,22,18,24,16]})
        c.store.ingest({"kind":"hardware","app":292030,"metrics":{"gpu_busy_pct":75,"vram_total_mib":1024,"gtt_used_mib":2048}})
        c.store.checkpoint()
        await real_sleep(100)
    clock=iter(range(0,20000,45))
    with patch.object(fm.uuid,"uuid4",return_value=SimpleNamespace(hex="a"*32)),patch.object(fm,"time",SimpleNamespace(time=time.time,monotonic=lambda:next(clock))),patch.object(fm.asyncio,"sleep",instant),patch.object(fm.Hardware,"sample",return_value={"gpu_busy_pct":0.0}),patch.object(c,"measure_benchmark",benchmark),patch.object(c,"collector",collector):
        p=await c.begin(before);assert p["phase"]=="prepared",p
        launch=p["launch"];assert launch.startswith("DECKBILD_REALISM_INSPECT=1 DECKBILD_REALISM_SUBMIT_OBSERVE=1 ")
        await c.confirm(launch)
        await asyncio.wait_for(c.task,35)
    assert c.phase=="finished",(c.phase,c.error,c.report)
    assert len(c.box.pending())==1
    raw=c.box.pending()[0].read_bytes();report=json.loads(raw)
    assert encode(report)==raw and c.box.enqueue(c.report)==c.receipt
    assert b"/do/not/export" not in raw and not report["execution"] and not report["runtime_approved"]
    assert report["stages"]["environment"]["data"]["lab_version"]=="0.4.55"
    assert all(report["summary"][k]=="passed" for k in ("environment","hardware","fsr"))
    g=report["stages"]["gameplay"];d=g["data"];a=d["input_acceptance"]
    assert d["direct_input_status"]=="reported" and d["live_readback_status"]=="reported",d
    assert d["observation_status"]=="missing" and a["complete"]==gpu_complete,(a,g["reason"])
    assert (g["status"]=="passed")==expected,(g["status"],a)
    identity=d["runtime_identity"]
    assert identity["run_id"]==report["run_id"] and identity["corroborated"]==(mode in ("complete","single")),identity
    assert identity["witness"]["status"]==("missing" if mode=="missing" else "wrong_revision" if mode=="wrong" else "matched_revision"),identity
    assert identity["module"]["status"]==("mapping_unconfirmed" if mode=="unmapped" else "matched_backing_file"),identity
    assert not identity["loaded_bytes_verified"] and not identity["runtime_approved"]
    assert b"/proc/" not in raw and b"dxgi.dll" not in raw
    assert a["readbacks"]==(3 if gpu_complete else 1)
    assert abs(a["depth"]["mean"]-(.5 if gpu_complete else .375))<.0001 and a["motion"]["mean_magnitude"]==171/32
    assert a["sample_count"]==(768 if gpu_complete else 256)
    e=d["live_readback_evidence"]
    assert [r["counters"][4] for r in e["rows"]]==([6291328,8388480,10485632] if gpu_complete else [6291328])
    assert [r["code"] for r in e["admission"]]==([23,23,23,6] if gpu_complete else [23]) and all(r["lease_bound"] for r in e["admission"])
    assert all(r["native_depth_format"]==19 and r["depth_row_pitch"]==3584 for r in d["live_readback_evidence"]["rows"])
    # In production the user can stop with the game open; the fixture closes
    # the simulated game after release before restoring the options.
    r=await c.restore(launch)
    assert r.get("phase")=="restore_prepared" and r["launch"]==before,r
    r=await c.restore(before,confirm=True);assert r["phase"]=="released" and not c.release_pending,r
    assert all(x in ops for x in ("prepare","confirm","arm","probe","live_readback_snapshot","direct_input_snapshot","runtime_identity_snapshot","release","restore_plan","restore_confirm"))
    print(json.dumps({"fixture_only":True,"mode":sys.argv[3],"summary":report["summary"],"input_acceptance":a,"runtime_identity":identity,"queue_entries":len(c.box.pending()),"restored":True,"ops":ops}))
asyncio.run(exercise())
'''
class Pair(FixedBridgeTests):
    def exercise(self,mode):
        async def run():
            self.plugin.lock=asyncio.Lock()
            if mode=="complete":
                p=self.activate("fsr3",self.original);old=self.plugin._read(self.appid)
                old["launch"]=old["launch"].replace("DECKBILD_REALISM_SUBMIT_OBSERVE=1 ","")
                self.profile.write_text(json.dumps(old));before=old["launch"]
            else:before=self.apply("fsr3","off",self.original)
            original=self.plugin._read(self.appid)
            invoke=self.bridge.invoke;written=False;mapping=None
            # Actual packaged DLL bytes mapped executable in this Linux
            # fixture process. Game attribution and native log witness are
            # simulated, not loaded PE execution or a physical run.
            proxy=self.target/"dxgi.dll"
            self.bridge.runtime=SimpleNamespace(processes=lambda app:[os.getpid()] if self.running else [],
                snapshot=lambda *args:{os.getpid():(Path("/proc/self"),1,None,{"dx12"})} if self.running else {},
                owned_proxy=lambda *args:proxy,start_ticks=lambda p:1,matches_app=lambda *args:True)
            def wrapped(req):
                nonlocal written,mapping
                op=req["op"]
                if op=="probe" and not written:
                    marker=self.target/NAME
                    assert PAT.fullmatch(marker.read_bytes())[1]==RUN.encode()
                    self.running=True
                    raw=b"/do/not/export\n"+DIRECT+b"\n"+DIRECT.replace(b"route=1",b"route=3")+b"\n"
                    n=1 if mode=="single" else 3
                    # Inspect actual deployed proxy rather than assuming it
                    # is a regular file. The real runtime ownership helper
                    # must select the canonical backing path.
                    import hashlib
                    from test_checkpoint_bridge import main
                    actual_profile=self.plugin._read(self.appid)
                    actual=main.runtime.owned_proxy(self.target,self.appid,actual_profile)
                    print("PROXY_DIAGNOSTIC",json.dumps({"proxy_symlink":proxy.is_symlink(),
                        "proxy_digest_matches":hashlib.sha256(proxy.read_bytes()).hexdigest()==DLL_SHA256,
                        "owned_return_type":type(actual).__name__,
                        "owned_matches_resolved":actual is not None and Path(actual)==proxy.resolve(),
                        "owned_is_symlink":actual is not None and Path(actual).is_symlink()}),flush=True)
                    self.bridge.runtime.owned_proxy=main.runtime.owned_proxy
                    if mode!="unmapped":
                        with proxy.open("rb") as f:mapping=mmap.mmap(f.fileno(),0,flags=mmap.MAP_PRIVATE,prot=mmap.PROT_READ|mmap.PROT_EXEC)
                    if mode!="missing":
                        # Only deliberately negative case alters the original witness.
                        witness=WITNESSES[0]
                        if mode=="wrong":witness=witness.replace(BUILD_REVISION.encode(),b"0"*40)
                        raw+=witness+b"\n"
                    raw+=b"\n".join((ALL_ADM if n==3 else ADM[:1])+READS[:n])+b"\n"
                    (self.target/"DeckBildFSRObservation.log").write_bytes(raw)
                    written=True
                result=invoke(req)
                if op=="release":
                    if mapping is not None:mapping.close();mapping=None
                    self.running=False
                return result
            self.bridge.invoke=wrapped
            await self.bridge.start()
            try:
                proc=await asyncio.create_subprocess_exec(sys.executable,"-c",CLIENT,str(self.home),before,mode,cwd=str(lab),
                    env={**os.environ,"PYTHONPATH":os.pathsep.join((str(lab),str(lab_tests)))},
                    stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
                try:out,err=await asyncio.wait_for(proc.communicate(),60)
                finally:
                    if proc.returncode is None:proc.kill();await proc.wait()
                self.assertEqual(proc.returncode,0,err.decode()[-5000:]+out.decode()[-1500:])
                self.assertFalse(self.bridge.active())
                self.assertFalse((self.target/NAME).exists())
                p=self.plugin._read(self.appid);self.assertEqual(p["launch"],before)
                self.assertEqual(p["opti_version"],original["opti_version"])
                if mode=="complete":self.assertEqual(p,original)
                print("FULL_LAB_PAIR "+out.decode().strip())
            finally:
                if mapping is not None:mapping.close()
                await self.bridge.stop()
        asyncio.run(run())
    def test_real_vkd3d_single_receipt(self):self.exercise("single")
    def test_three_real_vkd3d_receipts_legacy_profile(self):self.exercise("complete")
    def test_missing_identity(self):self.exercise("missing")
    def test_wrong_identity(self):self.exercise("wrong")
    def test_unmapped_identity(self):self.exercise("unmapped")
if __name__=="__main__":
    r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([Pair(n) for n in ("test_real_vkd3d_single_receipt","test_three_real_vkd3d_receipts_legacy_profile","test_missing_identity","test_wrong_identity","test_unmapped_identity")]))
    sys.exit(not r.wasSuccessful())
