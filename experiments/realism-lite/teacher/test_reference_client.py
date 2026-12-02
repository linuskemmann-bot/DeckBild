import os,unittest
from pathlib import Path
from reference_client import plan,diagnostic
D="""GPU: example NVIDIA fixture
PCI vendor=0x10DE device=0x1234
DXGI driver: fixture
D3D12 device removed reason after execution: HRESULT 0x00000000
DLSSNR DLL module: C:/fixture/nvngx_dlssnr.dll
DLSSNR DLL version: fixture
Immediate-caller shim module: C:/fixture/caller/nvngx.dll
Feature create: Success (0x00000001)
Feature evaluate: Success (0x00000001)
Overall image evaluation result: Success (0x00000001)
Feature release: Success (0x00000001)
DLSSNR direct shutdown: Success (0x00000001)
Frames: 1 Reset: first frame only ScalingRatio=1
Controls: fixture
Color conversion: fixture
Resources: fixture
"""
class Client(unittest.TestCase):
    def test_plan(self):
        p=plan(Path(os.environ['PACKET']),Path('dlssnr-image.exe'),Path('never-executed'))
        self.assertFalse(p['executes']);self.assertEqual(len(p['commands']),20);self.assertTrue(all(c[-2:]==['--enabled','1'] for c in p['commands']))
    def test_diagnostics(self):
        self.assertEqual(diagnostic(D)['runtime_version'],'fixture')
        for s in (D.replace('0x10DE','0x1002'),D.replace('Feature evaluate: Success','Feature evaluate: Fail'),D.replace('HRESULT 0x00000000','HRESULT 0x887A0005'),D.replace('Frames: 1','Frames: 2')):
            with self.assertRaises(ValueError):diagnostic(s)
if __name__=='__main__':unittest.main()
