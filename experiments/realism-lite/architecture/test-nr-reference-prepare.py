import hashlib,runpy,tempfile,unittest
from pathlib import Path
M=runpy.run_path(str(Path(__file__).with_name('nr-reference-prepare.py')))
class ReferenceTests(unittest.TestCase):
    def test_identity(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.bin';p.write_bytes(b'fixture')
            M['verify'](p,7,hashlib.sha256(b'fixture').hexdigest())
            with self.assertRaises(ValueError):M['verify'](p,7,'0'*64)
            with self.assertRaises(ValueError):M['verify'](p,8,hashlib.sha256(b'fixture').hexdigest())
    def test_explicit_permission(self):
        with self.assertRaises(PermissionError):M['convert'](Path('missing'),Path('missing'),Path('missing'))
    def test_output_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);project=root/'project';project.mkdir();conv=root/'conv';conv.mkdir()
            for p in (project/'weights',conv/'weights'):
                with self.assertRaises(ValueError):M['private_output'](p,project,conv)
            other=root/'private'
            self.assertEqual(M['private_output'](other,project,conv),other)
            (other/'nr-model-b-gfx1030.nrwgt').write_bytes(b'existing')
            with self.assertRaises(FileExistsError):M['private_output'](other,project,conv)
if __name__=='__main__':unittest.main()
