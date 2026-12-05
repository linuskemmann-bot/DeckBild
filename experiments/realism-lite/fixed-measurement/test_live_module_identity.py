"""Real Linux executable mappings, same-UID local test fixture, no game."""
import hashlib,mmap,os,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from live_module_identity import backing_file,combine
from live_readback_identity import assess,MARKER
class ModuleIdentity(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.proxy=self.root/"dxgi.dll"
        self.data=b"MZ"+b"\x00"*4094;self.proxy.write_bytes(self.data)
        self.sha=hashlib.sha256(self.data).hexdigest()
        self.proc=Path("/proc/self")
        self.rt=SimpleNamespace(owned_proxy=lambda *a:self.proxy,processes=lambda a:[os.getpid()],
            snapshot=lambda *a:{os.getpid():(self.proc,1,None,None)},start_ticks=lambda p:1,matches_app=lambda *a:True)
    def audit(self,sha=None):return backing_file(self.rt,"292030",{},self.root,sha or self.sha)
    def mapped(self,path,prot=mmap.PROT_READ|mmap.PROT_EXEC):
        with path.open("rb") as f:return mmap.mmap(f.fileno(),0,flags=mmap.MAP_PRIVATE,prot=prot)
    def test_exact_backing_file(self):
        with self.mapped(self.proxy):
            result=self.audit()
            self.assertEqual(result["status"],"matched_backing_file")
            self.assertTrue(result["file_digest_matched"] and result["executable_mapping_matched"])
            self.assertFalse(result["loaded_bytes_verified"])
            run="a"*32;build="b"*40
            proof=combine(assess(MARKER+f"run={run} build={build}\n".encode(),run,build),result)
            self.assertTrue(proof["corroborated"]);self.assertFalse(proof["runtime_approved"])
            self.assertFalse(combine(assess(b"",run,build),result)["corroborated"])
    def test_unmapped(self):self.assertEqual(self.audit()["status"],"mapping_unconfirmed")
    def test_read_only_mapping(self):
        with self.mapped(self.proxy,mmap.PROT_READ):self.assertEqual(self.audit()["status"],"mapping_unconfirmed")
    def test_wrong_digest(self):
        with self.mapped(self.proxy):self.assertEqual(self.audit("0"*64)["status"],"wrong_digest")
    def test_same_bytes_different_inode(self):
        other=self.root/"other.dll";other.write_bytes(self.data)
        with self.mapped(other):self.assertEqual(self.audit()["status"],"mapping_unconfirmed")
    def test_replaced_file(self):
        with self.mapped(self.proxy):
            self.proxy.unlink();self.proxy.write_bytes(self.data)
            self.assertEqual(self.audit()["status"],"mapping_unconfirmed")
    def test_unowned_symlink(self):
        other=self.root/"other.dll";self.proxy.rename(other);self.proxy.symlink_to(other)
        self.rt.owned_proxy=lambda *a:None
        with self.mapped(other):self.assertEqual(self.audit()["status"],"unavailable")
    def test_owned_symlink(self):
        other=self.root/"other.dll";self.proxy.rename(other);self.proxy.symlink_to(other)
        with self.mapped(other):self.assertEqual(self.audit()["status"],"matched_backing_file")
    def test_owned_symlink_changed(self):
        other=self.root/"other.dll";self.proxy.rename(other);self.proxy.symlink_to(other)
        replacement=self.root/"replacement.dll";replacement.write_bytes(self.data)
        calls=0
        def owned(*args):
            nonlocal calls
            calls+=1
            if calls==2:self.proxy.unlink();self.proxy.symlink_to(replacement)
            return self.proxy
        self.rt.owned_proxy=owned
        with self.mapped(other):self.assertEqual(self.audit()["status"],"unavailable")
    def test_owned_foreign_path(self):
        other=self.root/"other.dll";other.write_bytes(self.data)
        self.rt.owned_proxy=lambda *a:other
        with self.mapped(other):self.assertEqual(self.audit()["status"],"unavailable")
    def test_changed_process(self):
        with self.mapped(self.proxy):
            self.rt.start_ticks=lambda p:2
            self.assertEqual(self.audit()["status"],"mapping_unconfirmed")
    def test_wrong_app(self):
        with self.mapped(self.proxy):
            self.rt.matches_app=lambda *a:False
            self.assertEqual(self.audit()["status"],"mapping_unconfirmed")
if __name__=="__main__":unittest.main(verbosity=2)
