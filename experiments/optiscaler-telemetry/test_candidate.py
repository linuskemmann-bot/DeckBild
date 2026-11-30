import hashlib,json,pathlib,struct,tempfile,unittest,zipfile
from deckbild_candidate import validate,UPSTREAM
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.temp.name)
        self.dll=self.root/"OptiScaler.dll"
        b=bytearray(100);b[:2]=b"MZ";struct.pack_into("<I",b,60,64);b[64:68]=b"PE\0\0";struct.pack_into("<H",b,68,0x8664);struct.pack_into("<H",b,86,0x2000);struct.pack_into("<H",b,88,0x20b);self.dll.write_bytes(b)
        self.source=self.root/"OptiScaler-corresponding-source.zip"
        with zipfile.ZipFile(self.source,"w") as z:
            for n in ("OptiScaler/LICENSE","OptiScaler/OptiScaler/inputs/FfxApi_Dx12.cpp","OptiScaler/OptiScaler/inputs/DeckBildProbe.h","DeckBild-experiment/UPSTREAM.txt"):z.writestr(n,"fixture")
        self.manifest=self.root/"candidate.json"
        self.data={"schema":1,"channel":"experimental-ci-only","upstream_commit":UPSTREAM,"device_tested":False,"installation_approved":False,"dll_sha256":sha(self.dll),"source_sha256":sha(self.source)}
        self.write()
    def write(self):self.manifest.write_text(json.dumps(self.data))
    def tearDown(self):self.temp.cleanup()
    def test_valid(self):
        r=validate(self.root,sha(self.manifest));self.assertFalse(r["installation_approved"]);self.assertEqual(r["id"],"telemetry-0.9.5-"+sha(self.dll)[:12])
    def test_manifest_not_self_approved(self):
        with self.assertRaises(ValueError):validate(self.root,"0"*64)
        self.data["installation_approved"]=True;self.write()
        with self.assertRaises(ValueError):validate(self.root,sha(self.manifest))
    def test_modified_dll(self):
        self.dll.write_bytes(b"foreign")
        with self.assertRaises(ValueError):validate(self.root,sha(self.manifest))
    def test_wrong_architecture_even_with_matching_hash(self):
        b=bytearray(self.dll.read_bytes());struct.pack_into("<H",b,68,0x14c);self.dll.write_bytes(b);self.data["dll_sha256"]=sha(self.dll);self.write()
        with self.assertRaises(ValueError):validate(self.root,sha(self.manifest))
    def test_source_missing(self):
        with zipfile.ZipFile(self.source,"w") as z:z.writestr("README","fixture")
        self.data["source_sha256"]=sha(self.source);self.write()
        with self.assertRaises(ValueError):validate(self.root,sha(self.manifest))
