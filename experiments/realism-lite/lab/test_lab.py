import base64,json,tempfile,unittest,urllib.error
from pathlib import Path
from telemetry import Store
from private_sync import GitHubSync
class FakeSync(GitHubSync):
    def __init__(self,path,private=True):
        super().__init__(path);self.private=private;self.calls=[];self.files={}
    def request(self,cfg,method,suffix='',data=None):
        self.calls.append((method,suffix))
        if not suffix:return {'private':self.private,'visibility':'private' if self.private else 'public','full_name':cfg['repo'],'default_branch':'main'}
        name=suffix.split('?')[0]
        if method=='GET':
            if name in self.files:return {'type':'file','content':self.files[name]}
            raise urllib.error.HTTPError('https://api.github.com',404,'missing',None,None)
        self.files[name]=data['content'];return {'ok':True}
class Tests(unittest.TestCase):
    def test_collection_and_persistence(self):
        with tempfile.TemporaryDirectory() as t:
            s=Store(t);s.focus(769);self.assertIsNone(s.active);s.focus(292030)
            s.ingest({'kind':'sample','app':292030,'ms':[10,20,60,float('nan'),-1,True]})
            s.ingest({'kind':'sample','app':1,'ms':[100]});r=s.report()
            self.assertEqual(r['sample_count'],3);self.assertEqual(r['fps_from_mean'],33.33);self.assertEqual(r['over_50ms'],1)
            s.focus(100);records=json.loads(s.export())['reports'];self.assertEqual(records[0]['status'],'focus_changed')
            self.assertEqual(records[0]['app_id'],292030);self.assertEqual(s.active['app_id'],100)
    def test_invalid_and_empty(self):
        with tempfile.TemporaryDirectory() as t:
            s=Store(t);s.focus(True);self.assertIsNone(s.active);s.focus(4)
            s.ingest({'kind':'sample','app':4,'ms':[1]*4097});self.assertEqual(s.report()['sample_count'],0)
            s.finish('stopped');self.assertEqual(json.loads(s.export())['reports'][0]['sample_count'],0)
    def test_retention(self):
        with tempfile.TemporaryDirectory() as t:
            s=Store(t)
            for i in range(1,111):s.focus(i);s.finish('stopped')
            self.assertEqual(len(list(Path(t).glob('*.json'))),100);self.assertEqual(len(json.loads(s.export())['reports']),20)
    def test_private_upload_idempotent(self):
        with tempfile.TemporaryDirectory() as t:
            c=FakeSync(Path(t)/'cfg.json');c.configure('owner/repo','token-123456789012345')
            self.assertEqual(c.path.stat().st_mode&0o777,0o600)
            r={'session_id':'a'*32,'status':'stopped','sample_count':10,'app_id':1,'secret':'never-upload'}
            self.assertTrue(c.upload(r));self.assertTrue(c.upload(r));self.assertEqual(sum(m=='PUT' for m,_ in c.calls),1)
            self.assertNotIn('secret',json.loads(base64.b64decode(next(iter(c.files.values())))))
            c.private=False
            with self.assertRaises(ValueError):c.upload(dict(r,session_id='b'*32))
            self.assertEqual(len(c.files),1)
            c.disable();self.assertIsNone(c.config())
    def test_public_and_invalid_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            c=FakeSync(Path(t)/'cfg.json',False)
            with self.assertRaises(ValueError):c.configure('owner/repo','token-123456789012345')
            self.assertFalse(c.path.exists())
            with self.assertRaises(ValueError):c.configure('owner/../x','token-123456789012345')
    def test_recording_not_uploaded(self):
        with tempfile.TemporaryDirectory() as t:
            c=FakeSync(Path(t)/'cfg.json');c.configure('owner/repo','token-123456789012345')
            self.assertFalse(c.upload({'session_id':'a'*32,'status':'recording','sample_count':1}))
            self.assertFalse(c.upload({'session_id':'a'*32,'status':'stopped','sample_count':0}))
            self.assertEqual(len(c.files),0)
if __name__=='__main__':unittest.main()
