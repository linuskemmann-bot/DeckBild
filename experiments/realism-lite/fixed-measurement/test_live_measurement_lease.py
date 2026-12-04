import os,tempfile,unittest
from pathlib import Path
from live_measurement_lease import renew,revoke,NAME,PAT
A="a"*32;B="b"*32
class Test(unittest.TestCase):
    def test_expiry_ownership_and_stop(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/NAME;renew(root,A,100)
            self.assertEqual(PAT.fullmatch(p.read_bytes())[2],b"00000000112")
            self.assertEqual(p.stat().st_mode&0o777,0o600)
            with self.assertRaises(ValueError):renew(root,B,111)
            with self.assertRaises(ValueError):revoke(root,B)
            renew(root,A,105);self.assertEqual(PAT.fullmatch(p.read_bytes())[2],b"00000000117")
            renew(root,B,117);revoke(root,B);self.assertFalse(p.exists())
    def test_foreign_file_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);other=root/"other";other.write_text("unchanged")
            p=root/NAME;p.symlink_to(other)
            with self.assertRaises(OSError):renew(root,A,100)
            p.unlink();os.link(other,p)
            with self.assertRaises(ValueError):renew(root,A,100)
            self.assertEqual(other.read_text(),"unchanged")
if __name__=="__main__":unittest.main()
