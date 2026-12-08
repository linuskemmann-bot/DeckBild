"""Synthetic scalar rejection tests only; no physical GPU evidence."""
import copy,hashlib,tempfile,unittest
from pathlib import Path
from native_stage_timing_receipt import canonical,read_stage_timing,same_total,SCHEMA
class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.detail=dict(schema=SCHEMA,frame=0,generation=1,ticks=50000,frequency=10000000,
                         stage_ticks=[1000,8000,4000,16000,15000,1000,5000],fixture_only=True,runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False)
        a=dict(vendor=4098,device=5173,software_flag=0)
        self.base=dict(schema="native-alpha-hardware-probe-v1",status="passed",fixture_only=True,candidate_adapter_only=True,last_reset_bit_exact=True,
                       runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False,adapters={"bypass":dict(a),"probe":dict(a)},model_ms=5.,
                       modes={"probe":[dict(frame="0",cost_frame="0",cost_valid="1",recorded="1",restored="1",cost_ms="5")]},log_sha256={})
        self.marker="NATIVE_TIMING_EXPORT present=1\n"
        self.row="NATIVE_STAGE_TIMING frame=0 generation=1 ticks=50000 frequency=10000000 stages=1000,8000,4000,16000,15000,1000,5000 guards=passed\n"
        self.put("bypass",self.marker);self.put("probe",self.marker+self.row)
    def put(self,mode,s):
        p=self.root/mode/"stdout.log";p.parent.mkdir(exist_ok=True)
        raw=s.encode();p.write_bytes(raw);self.base["log_sha256"][mode]=hashlib.sha256(raw).hexdigest()
    def read(self):return read_stage_timing(self.root,self.base,{5173})
    def test_exact(self):self.assertEqual(self.read(),self.detail)
    def test_changed_log(self):
        (self.root/"probe/stdout.log").write_text(self.marker+self.row+"changed")
        with self.assertRaises(ValueError):self.read()
    def test_timing_on_bypass(self):
        self.put("bypass",self.marker+self.row)
        with self.assertRaises(ValueError):self.read()
    def test_duplicate_timing(self):
        self.put("probe",self.marker+self.row+self.row)
        with self.assertRaises(ValueError):self.read()
    def test_missing_export(self):
        self.put("probe",self.row)
        with self.assertRaises(ValueError):self.read()
    def test_wrong_generation(self):
        self.put("probe",self.marker+self.row.replace("generation=1","generation=2"))
        with self.assertRaises(ValueError):self.read()
    def test_bad_sum(self):
        self.put("probe",self.marker+self.row.replace("50000","49999"))
        with self.assertRaises(ValueError):self.read()
    def test_cost_mismatch(self):
        self.base["model_ms"]=4.9
        with self.assertRaises(ValueError):self.read()
    def test_bad_pci(self):
        with self.assertRaises(ValueError):read_stage_timing(self.root,self.base,{1})
    def test_inactive_frame(self):
        self.base["modes"]["probe"][0]["recorded"]="0"
        with self.assertRaises(ValueError):self.read()
    def test_invalid_integer(self):
        for v in (True,-1,2**64,1.0):
            with self.subTest(v=v),self.assertRaises(ValueError):canonical(dict(self.detail,frequency=v))
    def test_bad_extra(self):
        with self.assertRaises(ValueError):canonical(dict(self.detail,raw_log="private"))
        with self.assertRaises(ValueError):canonical(dict(self.detail,runtime_approved=True))
    def test_nonfinite_cost(self):
        for ms in (True,float("nan"),float("inf"),0,-1):
            with self.subTest(ms=ms),self.assertRaises(ValueError):same_total(self.detail,ms)
    def test_oversized_log(self):
        self.put("probe",self.marker+self.row+"x"*(2*1024*1024))
        with self.assertRaises(ValueError):self.read()
if __name__=="__main__":unittest.main(verbosity=2)
