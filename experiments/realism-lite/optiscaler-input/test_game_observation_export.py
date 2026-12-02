import json, os, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
from game_observation_export import capture, LOG_NAME, MAX_AGE_NS
from test_game_observation import A, B, L, S
from game_observation import MAX_BYTES

class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.log=self.root/LOG_NAME
        self.start=time.time_ns()-1_000_000_000
    def write(self, text):
        self.log.write_bytes(text)
        return time.time_ns()
    def test_valid(self):
        now=self.write(("/home/private/path token\n"+"\n".join((A,B,L,S))+"\n").encode())
        r=capture(self.root,self.start,now)
        self.assertEqual(len(r["samples"]["actual_fsr_before_dispatch"]),1)
        self.assertFalse(r["execution"])
        self.assertFalse(r["runtime_approved"])
        self.assertNotIn("/home",json.dumps(r))
    def test_stale(self):
        now=self.write((A+"\n").encode())
        with self.assertRaises(ValueError):capture(self.root,now+1,now+2)
        with self.assertRaises(ValueError):capture(self.root,self.start,now+MAX_AGE_NS+1)
    def test_missing_and_partial(self):
        with self.assertRaises(OSError):capture(self.root,self.start)
        for text in ((B+"\n").encode(), A.encode(), (A+" secret=abc\n").encode()):
            now=self.write(text)
            with self.assertRaises(ValueError):capture(self.root,self.start,now)
    def test_oversize(self):
        with self.log.open("wb") as f:f.truncate(MAX_BYTES+1)
        with self.assertRaises(ValueError):capture(self.root,self.start)
    def test_symlink_hardlink_and_nonregular(self):
        other=self.root/"other"
        other.write_text(A+"\n")
        self.log.symlink_to(other)
        with self.assertRaises(OSError):capture(self.root,self.start)
        self.log.unlink()
        os.link(other,self.log)
        with self.assertRaises(ValueError):capture(self.root,self.start)
        self.log.unlink()
        os.mkfifo(self.log)
        with self.assertRaises(ValueError):capture(self.root,self.start)
    def test_invalid_time(self):
        for started in (None,0,True,-1):
            with self.assertRaises(ValueError):capture(self.root,started)
    def test_truncated_samples(self):
        now=self.write(((A+"\n")*129).encode())
        with self.assertRaises(ValueError):capture(self.root,self.start,now)
if __name__=="__main__":unittest.main()
