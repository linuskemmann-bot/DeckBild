"""End-to-end actual fixture aggregate -> safe log -> socket -> Lab report.
Fixture provenance remains isolated WARP, never publish this as a device report.
"""
import asyncio,json,os,sys,unittest
from pathlib import Path
lab=Path(sys.argv.pop(2)).resolve()
fixture=Path(sys.argv.pop(2)).read_text().splitlines()
from test_checkpoint_bridge import FixedBridgeTests,RUN
from live_readback_schema import summarize
MARKER="FIXTURE stage=live_depth_motion "
records=[x for x in fixture if x.startswith(MARKER)]
assert len(records)==1 and any("exact output parity; isolated WARP only" in x for x in fixture)
LINE=records[0].replace("FIXTURE ","DeckBild Realism live readback: ",1).encode()
CLIENT=r'''
import asyncio,json,sys
from pathlib import Path
from fixed_measurement import Bridge,render_inputs
from live_readback_client import receipt
from fixed_report import gameplay
async def run():
    b=Bridge(Path(sys.argv[1])/"DeckBild Lab")
    data={"duration_s":150,"segments":[],"segments_total":0,"performance_status":"missing",
          "observation_status":"missing","observation":None}
    data.update(await receipt(b,sys.argv[2],True))
    data["render_inputs"]=render_inputs(data);gameplay(data)
    print(json.dumps(data))
asyncio.run(run())
'''
class Pair(FixedBridgeTests):
    def test_actual_warp_receipt_over_socket(self):
        async def exercise():
            self.plugin.lock=asyncio.Lock()
            await self.bridge.start()
            try:
                p=self.activate("fsr3",self.original)
                self.call("prepare",before=p["launch"],consent=True)
                self.call("confirm",options=p["launch"])
                self.assertEqual(self.call("arm",options=p["launch"])["live_readback_protocol"],1)
                from live_measurement_lease import NAME,PAT
                marker=self.target/NAME
                self.assertEqual(PAT.fullmatch(marker.read_bytes())[1],RUN.encode())
                self.running=True
                log=self.target/"DeckBildFSRObservation.log"
                log.write_bytes(b"private /do/not/export\n"+LINE+b"\n")
                self.call("probe")
                log.unlink()
                proc=await asyncio.create_subprocess_exec(sys.executable,"-c",CLIENT,str(self.home),RUN,
                    cwd=str(lab),env={**os.environ,"PYTHONPATH":str(lab)},
                    stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
                try:out,err=await asyncio.wait_for(proc.communicate(),35)
                finally:
                    if proc.returncode is None:proc.kill();await proc.wait()
                self.assertEqual(proc.returncode,0,err.decode()[-2000:])
                self.assertNotIn(b"/do/not/export",out)
                data=json.loads(out)
                self.assertFalse(marker.exists())
                self.assertEqual(data["live_readback_status"],"reported")
                row=data["live_readback_evidence"]["rows"][0]
                self.assertEqual(row["copy_bytes"],109184)
                self.assertEqual(summarize(row["counters"])["motion_mean_px"],171/32)
                self.assertEqual(data["render_inputs"]["depth"]["mean"],1.0)
                self.assertAlmostEqual(data["render_inputs"]["motion"]["mean"],171/32,places=5)
                self.assertEqual(data["observation_status"],"missing")
                self.assertEqual(self.call("release")["phase"],"released")
                self.assertFalse(marker.exists())
                print("PASS actual isolated WARP fixture values through exact host/Lab socket after log removal; no upload")
            finally:await self.bridge.stop()
        asyncio.run(exercise())
if __name__=="__main__":
    r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([Pair("test_actual_warp_receipt_over_socket")]))
    sys.exit(not r.wasSuccessful())
