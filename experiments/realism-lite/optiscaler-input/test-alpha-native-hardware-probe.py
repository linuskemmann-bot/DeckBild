"""Synthetic negative/positive tests; never evidence of physical GPU execution."""
from array import array
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("probe",Path(__file__).with_name("verify-alpha-native-hardware-probe.py"))
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
p.W,p.H=2,2
class Test(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        for mode in p.MODES:
            d=self.root/mode;d.mkdir()
            rows=["NATIVE_REVIEW_ADAPTER vendor=4098 device=1234 software_flag=0",
                  "NATIVE_REVIEW_BACKEND_OPEN_PASS version=3.1.6"]
            for i in range(3):
                active=mode=="probe" and i==0
                rows.append(f"NATIVE_ALPHA_FRAME mode={mode} frame={i} recorded={int(active)} restored={int(active)} route={3 if active else 1 if mode=='bypass' else 2} load_known=0 gpu_percent=0 cost_valid={int(active)} cost_frame=0 cost_ms={1.5 if active else 0} retired=1 fixture_only=1 runtime_approved=0")
                a=array("f",[.25+(.01 if active else 0),.25,.25,1]*4)
                (d/f"out-{i}.f32").write_bytes(a.tobytes())
            rows.append(f"ALPHA_SEQUENCE_PASS mode={mode} frames=3 fixture_only=1 runtime_approved=0")
            (d/"stdout.log").write_text("\n".join(rows)+"\n")
    def edit(self,old,new,mode="probe"):
        path=self.root/mode/"stdout.log";s=path.read_text();self.assertIn(old,s);path.write_text(s.replace(old,new,1))
    def deny(self):
        with self.assertRaises((ValueError,KeyError,EOFError)):
            p.verify(self.root)
    def test_subbudget(self):
        r=p.verify(self.root);self.assertEqual(r["status"],"passed");self.assertTrue(r["within_2ms"]);self.assertEqual(r["changed_pixels"],4);self.assertFalse(r["physical_hardware_attested"])
    def test_overbudget(self):
        self.edit("cost_ms=1.5","cost_ms=12.5")
        r=p.verify(self.root);self.assertFalse(r["within_2ms"]);self.assertFalse(r["runtime_approved"])
    def test_software_vendor(self):
        self.edit("vendor=4098 device=1234","vendor=65541 device=0");self.deny()
    def test_software_flag(self):
        self.edit("software_flag=0","software_flag=1");self.deny()
    def test_mixed_adapter(self):
        self.edit("device=1234","device=5678");self.deny()
    def test_false_load(self):
        self.edit("load_known=0","load_known=1");self.deny()
    def test_wrong_route(self):
        self.edit("route=2","route=3");self.deny()
    def test_nonfinite_cost(self):
        self.edit("cost_ms=1.5","cost_ms=inf");self.deny()
    def test_duplicate_field(self):
        self.edit("route=3","route=3 route=3");self.deny()
    def test_missing_backend(self):
        self.edit("NATIVE_REVIEW_BACKEND_OPEN_PASS","MISSING");self.deny()
    def test_unchanged(self):
        (self.root/"probe/out-0.f32").write_bytes((self.root/"bypass/out-0.f32").read_bytes());self.deny()
    def test_wrong_reset(self):
        (self.root/"probe/out-2.f32").write_bytes((self.root/"probe/out-0.f32").read_bytes());self.deny()
    def test_truncated_frame(self):
        (self.root/"probe/out-0.f32").write_bytes(b"bad");self.deny()
if __name__=="__main__":
    unittest.main(verbosity=2)
