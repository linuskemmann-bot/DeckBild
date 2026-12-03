"""Host bridge native protocol tests, using a deliberately synthetic producer.
No game files, DLLs, actual runtime data or stock launch mutation.
"""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from measurement_bridge import SessionBridge
RUN="a"*32
OTHER="b"*32
def validate(value,run):
    if set(value)!={"run_id","ffx"} or value["run_id"]!=run or not isinstance(value["ffx"],list):raise ValueError("foreign")
class Producer:
    def __init__(self):
        self.open=[];self.closed=[];self.freeze_count=0;self.allowed=True;self.close_ok=True
    def begin(self,run,selection):
        if not self.allowed:return None
        self.open.append(run);return run
    def freeze(self,lease):
        self.freeze_count+=1
        return {"run_id":lease,"ffx":[{"fixture":True}]}
    def close(self,lease):
        if not self.close_ok:raise OSError("failure")
        self.closed.append(lease)
class HostTests(unittest.TestCase):
    def setUp(self):
        # Source-only unit tests have no packaged DeckBild dependencies.
        pin=patch.dict(sys.modules,{"realism_pin":SimpleNamespace(ID="fixture")})
        pin.start();self.addCleanup(pin.stop)
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.running=False
        self.producer=Producer()
        async def run(fn,*args):return fn(*args)
        self.plugin=SimpleNamespace(_file=lambda app:self.root/"absent.json",_read=lambda app:{},_run=run)
        self.runtime=SimpleNamespace(processes=lambda app:[1] if self.running else [])
        self.bridge=SessionBridge(self.plugin,self.root,self.runtime,self.producer,validate)
    def call(self,op,run=RUN,**fields):
        return self.bridge.invoke(dict(schema=1,run=run,op=op,**fields))
    def test_live_snapshot_freeze_release(self):
        self.running=True
        self.assertEqual(self.call("attach")["native_evidence_protocol"],1)
        first=self.call("native_snapshot")["evidence"]
        first["ffx"].clear()
        self.assertEqual(len(self.call("native_snapshot")["evidence"]["ffx"]),1)
        self.assertEqual(self.producer.freeze_count,1)
        with self.assertRaisesRegex(ValueError,"session_missing"):self.call("native_snapshot",run=OTHER)
        self.assertEqual(self.call("release")["phase"],"released")
        self.assertEqual(self.producer.closed,[RUN]);self.assertTrue(self.running)
        self.assertFalse(self.bridge.active())
    def test_arm_before_game_then_negotiate(self):
        self.call("prepare",before=None,consent=True)
        self.call("confirm",options=None)
        self.assertNotIn("native_evidence_protocol",self.call("arm",options=None))
        self.assertNotIn("native_evidence_protocol",self.call("probe"))
        self.running=True
        self.assertEqual(self.call("probe")["native_evidence_protocol"],1)
        self.running=False
        self.assertEqual(self.call("probe")["native_evidence_protocol"],1)
        self.assertEqual(self.call("native_snapshot")["evidence"]["run_id"],RUN)
        self.call("release")
        self.assertEqual(self.producer.open,[RUN]);self.assertEqual(self.producer.closed,[RUN])
    def test_no_producer_no_stock_change(self):
        self.bridge=SessionBridge(self.plugin,self.root,self.runtime)
        self.running=True
        self.assertNotIn("native_evidence_protocol",self.call("attach"))
        with self.assertRaisesRegex(ValueError,"native_host_unavailable"):self.call("native_snapshot")
        self.call("release")
        self.assertEqual(list(self.root.iterdir()),[])
    def test_failed_identity_not_advertised_until_verified(self):
        self.running=True;self.producer.allowed=False
        self.assertNotIn("native_evidence_protocol",self.call("attach"))
        self.producer.allowed=True
        self.assertEqual(self.call("probe")["native_evidence_protocol"],1)
        self.call("release")
    def test_false_lease_is_denied_and_false_close_keeps_ownership(self):
        self.running=True
        self.producer.begin=lambda run,selection:False
        self.assertNotIn("native_evidence_protocol",self.call("attach"))
        with self.assertRaisesRegex(ValueError,"native_host_unavailable"):self.call("native_snapshot")
        self.producer.begin=lambda run,selection:run
        self.assertEqual(self.call("probe")["native_evidence_protocol"],1)
        self.producer.close=lambda lease:False
        with self.assertRaisesRegex(ValueError,"native_release_pending"):self.call("release")
        self.assertTrue(self.bridge.active())
        self.producer.close=lambda lease:True
        self.assertEqual(self.call("release")["phase"],"released")
        self.assertFalse(self.bridge.active())
    def test_invalid_receipt_and_failed_release(self):
        self.running=True;self.call("attach")
        self.producer.freeze=lambda lease:{"run_id":OTHER,"ffx":[]}
        with self.assertRaisesRegex(ValueError,"native_receipt_invalid"):self.call("native_snapshot")
        self.producer.close_ok=False
        with self.assertRaisesRegex(ValueError,"native_release_pending"):self.call("release")
        self.assertTrue(self.bridge.active())
        self.producer.close_ok=True;self.call("release")
        self.assertFalse(self.bridge.active())
    def test_real_socket_negotiation(self):
        self.running=True
        async def exercise():
            await self.bridge.start()
            async def rpc(op):
                reader,writer=await asyncio.open_unix_connection(str(self.bridge.path))
                writer.write(json.dumps(dict(schema=1,run=RUN,op=op)).encode()+b"\n")
                await writer.drain();answer=json.loads(await reader.readline())
                writer.close();await writer.wait_closed()
                return answer
            try:
                self.assertEqual((await rpc("attach"))["result"]["native_evidence_protocol"],1)
                self.assertEqual((await rpc("native_snapshot"))["result"]["evidence"]["run_id"],RUN)
                self.assertTrue((await rpc("release"))["ok"])
            finally:await self.bridge.stop()
        asyncio.run(exercise())
if __name__=="__main__":unittest.main()
