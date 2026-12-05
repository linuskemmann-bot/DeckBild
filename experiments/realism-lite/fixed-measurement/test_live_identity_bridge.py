"""Session-bounded host audit using a real log, real executable mapping and local journal.
Game/profile attribution and the unrelated observation reducer are fixture doubles.
"""
import hashlib,mmap,os,sys,tempfile,time,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from measurement_bridge_checkpoint import SessionBridge,log_slice,save_json
from live_readback_identity import MARKER
RUN="a"*32;BUILD="b"*40
def witness(run=RUN,build=BUILD):return MARKER+f"run={run} build={build}\n".encode()
class BridgeIdentity(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve();self.target=self.root/"game";self.target.mkdir()
        self.settings=self.root/"settings";self.settings.mkdir(mode=0o700)
        self.proxy=self.target/"dxgi.dll";self.proxy.write_bytes(b"MZ"+b"\x00"*4094)
        self.sha=hashlib.sha256(self.proxy.read_bytes()).hexdigest()
        self.log=self.target/"DeckBildFSRObservation.log";self.log.write_bytes(witness())
        self.started=time.time_ns()
        with patch.dict(sys.modules,{"game_observation":SimpleNamespace(MAX_BYTES=16*1024*1024,reduce=lambda raw:{})}):
            baseline=log_slice(self.target,self.started,baseline_only=True)
        self.current={"schema":1,"run":RUN,"phase":"armed","started_ns":self.started,
            "baseline":baseline,"seen_running":True}
        self.p={"observation_started_ns":self.started}
        self.rt=SimpleNamespace(owned_proxy=lambda *a:self.proxy,processes=lambda a:[os.getpid()],
            snapshot=lambda *a:{os.getpid():(Path("/proc/self"),1,None,None)},start_ticks=lambda p:1,matches_app=lambda *a:True)
        self.bridge=SessionBridge(None,self.settings,self.rt)
        self.modules={"live_identity_pin":SimpleNamespace(BUILD_REVISION=BUILD,DLL_SHA256=self.sha),
            "game_observation":SimpleNamespace(MAX_BYTES=16*1024*1024,reduce=lambda raw:{"samples":{"actual_fsr_before_dispatch":[]}})}
        with self.proxy.open("rb") as f:self.mapping=mmap.mmap(f.fileno(),0,flags=mmap.MAP_PRIVATE,prot=mmap.PROT_READ|mmap.PROT_EXEC)
        self.addCleanup(self.mapping.close)
    def append(self,data):
        with self.log.open("ab") as f:f.write(data)
    def audit(self):
        with patch.dict(sys.modules,self.modules):
            self.bridge.identity_checkpoint(self.current,self.p,self.target)
        return self.current["runtime_identity_receipt"]
    def test_baseline_and_exact_revision(self):
        self.assertEqual(self.audit()["witness"]["status"],"missing")
        self.append(witness())
        result=self.audit();self.assertTrue(result["corroborated"])
        self.assertFalse(result["loaded_bytes_verified"]);self.assertFalse(result["runtime_approved"])
        save_json(self.bridge.record,self.current)
        snap=self.bridge.invoke({"schema":1,"run":RUN,"op":"runtime_identity_snapshot"})
        self.assertEqual(snap,{"evidence":result,"historical":True})
        with self.assertRaisesRegex(ValueError,"session_missing"):
            self.bridge.invoke({"schema":1,"run":"c"*32,"op":"runtime_identity_snapshot"})
    def test_wrong_revision(self):
        self.append(witness(build="d"*40))
        result=self.audit();self.assertEqual(result["witness"]["status"],"wrong_revision")
        self.assertFalse(result["corroborated"])
    def test_partial_and_stale(self):
        self.append(witness(run="c"*32)+witness().rstrip(b"\n"))
        result=self.audit();self.assertEqual(result["witness"]["status"],"missing")
        self.assertFalse(result["corroborated"])
    def test_replaced_log(self):
        self.log.rename(self.target/"old.log");self.log.write_bytes(witness())
        result=self.audit();self.assertEqual(result["witness"]["status"],"missing")
        self.assertFalse(result["corroborated"])
    def test_replaced_backing_file(self):
        self.append(witness())
        data=self.proxy.read_bytes();self.proxy.unlink();self.proxy.write_bytes(data)
        result=self.audit();self.assertEqual(result["module"]["status"],"mapping_unconfirmed")
        self.assertFalse(result["corroborated"])
if __name__=="__main__":unittest.main(verbosity=2)
