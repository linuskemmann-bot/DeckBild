"""Prove the two exact packages exchange bounded evidence even with no dispatch."""
import asyncio,json,os,sys,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
lab=Path(sys.argv.pop(2)).resolve()
from test_checkpoint_bridge import FixedBridgeTests,RUN
CLIENT=r'''
import asyncio,json,sys
from pathlib import Path
from fixed_measurement import Bridge,render_inputs
from observation_transport import final_receipt
from observer_route_client import receipt
from fixed_report import gameplay
async def run():
    b=Bridge(Path(sys.argv[1])/"DeckBild Lab")
    try:
        await final_receipt(b,sys.argv[2],False)
    except ValueError as e:
        assert str(e)=="observation_backend_missing",str(e)
    else:raise AssertionError("must not invent a dispatch")
    data={"duration_s":120,"segments":[],"segments_total":0,"performance_status":"missing",
          "observation_status":"missing","observation":None}
    data.update(await receipt(b,sys.argv[2],True))
    data["render_inputs"]=render_inputs(data)
    gameplay(data)
    print(json.dumps(data))
asyncio.run(run())
'''
class Pair(FixedBridgeTests):
    def test_route_evidence_over_real_socket(self):
        async def exercise():
            self.plugin.lock=asyncio.Lock()
            await self.bridge.start()
            try:
                p=self.activate("fsr3",self.original)
                self.call("prepare",before=p["launch"],consent=True)
                self.call("confirm",options=p["launch"])
                self.assertEqual(self.call("arm",options=p["launch"])["route_evidence_protocol"],1)
                self.running=True
                proc=self.home/"123";proc.mkdir()
                (proc/"environ").write_bytes(b"SteamAppId=292030\0DECKBILD_REALISM_INSPECT=1\0SECRET=never-send\0")
                self.bridge.runtime=SimpleNamespace(processes=lambda app:[proc],snapshot=lambda ps,app:{123:(proc,42,set(),{"dx12"})},
                    owned_proxy=lambda *a:self.target/"dxgi.dll",mapped_pids=lambda samples,paths:{123},
                    start_ticks=lambda p:42,matches_app=lambda p,app:True)
                log=self.target/"DeckBildFSRObservation.log"
                log.write_text("private /do/not/export\nDeckBild Realism backend: stage=actual_fsr_before_dispatch bad=1\n")
                self.call("probe")
                process=await asyncio.create_subprocess_exec(sys.executable,"-c",CLIENT,str(self.home),RUN,
                    cwd=str(lab),env={**os.environ,"PYTHONPATH":str(lab)},
                    stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
                try:out,err=await asyncio.wait_for(process.communicate(),35)
                finally:
                    if process.returncode is None:process.kill();await process.wait()
                self.assertEqual(process.returncode,0,err.decode()[-2000:])
                self.assertNotIn(b"never-send",out)
                self.assertNotIn(b"/do/not/export",out)
                data=json.loads(out)
                r=data["observer_route_evidence"]
                self.assertEqual(data["observer_route_status"],"reported")
                self.assertEqual(data["observation_status"],"missing")
                self.assertEqual(data["render_inputs"]["depth"]["status"],"unavailable")
                self.assertEqual(r["proxy_gate_exact_polls"],1)
                self.assertEqual(r["dx12_proxy_polls"],1)
                self.assertEqual(r["ffx_proxy_polls"],1)
                self.assertEqual(r["backend_marker_max"],1)
                self.assertEqual(r["backend_valid_max"],0)
                self.assertEqual(r["malformed_max"],1)
                self.assertEqual(self.call("release")["phase"],"released")
                print("PASS exact packages: real socket, route evidence with no dispatch, privacy, canonical Lab validation")
            finally:await self.bridge.stop()
        asyncio.run(exercise())
if __name__=="__main__":
    r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([Pair("test_route_evidence_over_real_socket")]))
    sys.exit(not r.wasSuccessful())
