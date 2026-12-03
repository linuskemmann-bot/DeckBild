"""Run the exact packaged DeckBild server and Lab client in separate interpreters.
No actual game, network, GPU workload or device access; disposable managed profile.
"""
import asyncio, json, os, sys, unittest
from pathlib import Path
from unittest.mock import patch
# The existing fixture consumes argv[1] and imports the actual packaged server.
lab=Path(sys.argv.pop(2)).resolve()
from test_checkpoint_bridge import FixedBridgeTests, RUN, A, B, L, S, D

CLIENT=r'''
import asyncio,json,sys
from pathlib import Path
from fixed_measurement import Bridge
from observation_transport import final_receipt
from fixed_report import gameplay
from fixed_measurement import render_inputs
async def run():
    b=Bridge(Path(sys.argv[1])/"DeckBild Lab")
    report,t=await final_receipt(b,sys.argv[2],True)
    data={"duration_s":120,"segments":[],"segments_total":0,"performance_status":"missing",
          "observation_status":"partial" if t["source"]=="retained_checkpoint" else "passed" if report["full_sample_coverage"] else "partial",
          "observation":report,"observation_transport":t}
    data["render_inputs"]=render_inputs(data)
    gameplay(data)
    assert report["execution"] is False and report["runtime_approved"] is False
    print(json.dumps({"transport":t,"counts":report["sample_counts"],"status":data["observation_status"]}))
asyncio.run(run())
'''

class Pair(FixedBridgeTests):
    def test_exact_paired_transport(self):
        async def exercise():
            self.plugin.lock=asyncio.Lock()
            await self.bridge.start()
            try:
                # The actual server prepares and owns the temporary profile.
                prior=self.apply("fsr3","off",self.original)
                p=self.call("prepare",before=prior,consent=True)
                self.call("confirm",options=p["launch"]);self.call("arm",options=p["launch"])
                log=self.target/"DeckBildFSRObservation.log"
                self.running=True
                log.write_text("\n".join((A,B,L,S,D))+"\n")
                self.call("probe")
                self.running=False;log.unlink()
                # Final journal write fails, but validated checkpoint must
                # cross the actual socket and survive Lab canonical validation.
                original=self.bridge.invoke
                failures=0
                def invoke(r):
                    nonlocal failures
                    if r["op"]=="collect" and failures==0:
                        failures+=1
                        raise RuntimeError("synthetic private fault")
                    return original(r)
                with patch.object(self.bridge,"invoke",side_effect=invoke):
                    proc=await asyncio.create_subprocess_exec(sys.executable,"-c",CLIENT,str(self.home),RUN,
                        cwd=str(lab),env={**os.environ,"PYTHONPATH":str(lab)},
                        stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
                    try:out,err=await asyncio.wait_for(proc.communicate(),35)
                    finally:
                        if proc.returncode is None:proc.kill();await proc.wait()
                    self.assertEqual(proc.returncode,0,err.decode()[-2000:])
                    receipt=json.loads(out)
                self.assertEqual(receipt["transport"],{"source":"retained_checkpoint","cache":"saved","attempts":2})
                self.assertEqual(receipt["status"],"partial")
                self.assertEqual(receipt["counts"]["actual_fsr_before_dispatch"],1)
                self.assertEqual(self.call("release")["phase"],"restore_pending")
                self.assertEqual(self.call("restore_plan",options=p["launch"])["launch"],prior)
                self.call("restore_confirm",options=prior)
                self.assertFalse(self.bridge.active())
                print("PASS exact package pair: retry, checkpoint, validation, rollback")
            finally:await self.bridge.stop()
        asyncio.run(exercise())

if __name__=="__main__":
    r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([Pair("test_exact_paired_transport")]))
    sys.exit(not r.wasSuccessful())
