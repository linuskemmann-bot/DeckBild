"""Test the candidate host and exact Lab consumer over the real local socket."""
import asyncio,json,os,sys,unittest
from pathlib import Path
lab=Path(sys.argv.pop(2)).resolve()
from test_checkpoint_bridge import FixedBridgeTests,RUN
from test_direct_inputs import LINE
CLIENT=r'''
import asyncio,json,sys
from pathlib import Path
from fixed_measurement import Bridge,render_inputs
from direct_input_client import receipt
from observation_transport import final_receipt
from fixed_report import gameplay
async def run():
    b=Bridge(Path(sys.argv[1])/"DeckBild Lab")
    try:await final_receipt(b,sys.argv[2],False)
    except ValueError as e:assert str(e)=="observation_backend_missing"
    else:raise AssertionError("no backend sample")
    d={"duration_s":150,"segments":[],"segments_total":0,"performance_status":"missing",
       "observation_status":"missing","observation":None}
    d.update(await receipt(b,sys.argv[2],True))
    d["render_inputs"]=render_inputs(d);gameplay(d)
    print(json.dumps(d))
asyncio.run(run())
'''
class Pair(FixedBridgeTests):
    def test_direct_inputs_without_backend(self):
        async def exercise():
            self.plugin.lock=asyncio.Lock()
            await self.bridge.start()
            try:
                p=self.activate("fsr3",self.original)
                self.call("prepare",before=p["launch"],consent=True)
                self.call("confirm",options=p["launch"])
                self.assertEqual(self.call("arm",options=p["launch"])["direct_input_protocol"],1)
                self.running=True
                log=self.target/"DeckBildFSRObservation.log"
                log.write_bytes(b"private /do/not/export\n"+LINE+b"\n")
                self.call("probe")
                log.unlink()
                proc=await asyncio.create_subprocess_exec(sys.executable,"-c",CLIENT,str(self.home),RUN,
                    cwd=str(lab),env={**os.environ,"PYTHONPATH":str(lab)},
                    stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
                # Recreate identical log for final missing-backend path. The earlier
                # checkpoint is independently retained, never synthesized.
                log.write_bytes(LINE+b"\n")
                try:out,err=await asyncio.wait_for(proc.communicate(),35)
                finally:
                    if proc.returncode is None:proc.kill();await proc.wait()
                self.assertEqual(proc.returncode,0,err.decode()[-2000:])
                self.assertNotIn(b"/do/not/export",out)
                data=json.loads(out)
                self.assertEqual(data["direct_input_status"],"reported")
                self.assertEqual(data["direct_input_evidence"]["rows"][0]["depth_size"],[853,533])
                self.assertEqual(data["direct_input_evidence"]["rows"][0]["motion_scale"],[853,-533])
                self.assertFalse(data["direct_input_evidence"]["gpu_contents_verified"])
                self.assertEqual(self.call("release")["phase"],"released")
                print("PASS candidate host and Lab socket: engine resource descriptors retained without backend")
            finally:await self.bridge.stop()
        asyncio.run(exercise())
if __name__=="__main__":
    r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([Pair("test_direct_inputs_without_backend")]))
    sys.exit(not r.wasSuccessful())
