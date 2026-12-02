import unittest,tempfile,json
from pathlib import Path
from reference_replay import provenance,import_output,check_replay
class Reject(unittest.TestCase):
    def test_bad_kind(self):
        with self.assertRaises(ValueError):provenance({'kind':'nvidia-like'})
    def test_missing_provenance(self):
        with self.assertRaises(ValueError):provenance({'kind':'official_nvidia'})
    def test_reference_hash_and_order(self):
        import os,shutil
        root=Path(os.environ['RUNWAY_DATASET']);replay=Path(os.environ['RUNWAY_REPLAY']);reference=Path(os.environ['RUNWAY_CONTROL'])
        m,r=import_output(root,replay,reference);self.assertEqual(m['kind'],'synthetic_control');self.assertEqual(len(r),12)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'control';shutil.copytree(reference,p);m['clips'][0]['input_sha256']='0'*64
            (p/'reference.json').write_text(json.dumps(m))
            with self.assertRaises(ValueError):import_output(root,replay,p)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'control';shutil.copytree(reference,p);m=json.loads((p/'reference.json').read_text());m['clips'].reverse();(p/'reference.json').write_text(json.dumps(m))
            with self.assertRaises(ValueError):import_output(root,replay,p)
if __name__=='__main__':unittest.main()
