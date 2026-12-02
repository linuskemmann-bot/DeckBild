import os,json,shutil,tempfile,unittest
from pathlib import Path
import numpy as np
from static_reference import verify,read_receipt,quantize
class Reference(unittest.TestCase):
    def setUp(self):
        self.packet=Path(os.environ['PACKET']);self.control=Path(os.environ['CONTROL']);self.local=Path(os.environ['TRUTH'])
    def test_roundtrip(self):
        m=verify(self.packet,self.local);r,a=read_receipt(self.packet,self.control)
        self.assertEqual(r['provider'],'identity_control');self.assertEqual(len(a),len(m['frames']))
    def test_quantize(self):
        self.assertEqual(quantize(np.array([0.,.5,1.])).tolist(),[0,128,255])
        with self.assertRaises(ValueError):quantize(np.array([np.nan]))
    def test_tampered_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'control';shutil.copytree(self.control,p);m=json.loads((p/'receipt.json').read_text());m['frames'][0]['input_sha256']='0'*64;(p/'receipt.json').write_text(json.dumps(m))
            with self.assertRaises(ValueError):read_receipt(self.packet,p)
    def test_wrong_output(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'control';shutil.copytree(self.control,p);m=json.loads((p/'receipt.json').read_text());(p/m['frames'][0]['file']).write_bytes(b'wrong')
            with self.assertRaises(ValueError):read_receipt(self.packet,p)
if __name__=='__main__':unittest.main()
