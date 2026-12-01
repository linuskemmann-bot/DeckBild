"""Technical test fixture only, not a quality-approved HDR model."""
import hashlib,json,math,struct,sys,zipfile
from pathlib import Path
b=Path(__file__).resolve().parent/'build'
with zipfile.ZipFile(sys.argv[1]) as z:
    suffix='cap_0.08_2032.json'
    names=[n for n in z.namelist() if n==suffix or n.endswith('/'+suffix)]
    assert len(names)==1
    m=json.loads(z.read(names[0]))
assert m['encoding']=='scRGB' and m['cap']==.08 and m['runtime_approved'] is False
w=struct.pack('<375f',*m['weights'])
assert all(math.isfinite(x) for x in struct.unpack('<375f',w))
assert hashlib.sha256(w).hexdigest()=='c8cb44e2ecd9269343475e950daf3bb67b48e8ade4498b2b5d2475297edf7565'
items={'weights':w}
for n in ('hdr_fixture_scrgb','hdr_fixture_pq'):
    d=(b/(n+'.dxbc')).read_bytes()
    assert d[:4]==b'DXBC' and 32<=len(d)<=1024*1024
    items[n]=d
lines=['#pragma once','namespace realism::hdr_fixture {']
for n,d in items.items():
    lines+=['// SHA256 '+hashlib.sha256(d).hexdigest(),'inline constexpr unsigned char '+n+'[] = {']
    lines+=['    '+','.join(map(str,d[i:i+24]))+',' for i in range(0,len(d),24)]
    lines+=['};']
lines+=['}']
(b/'embedded-hdr-fixture.h').write_text('\n'.join(lines)+'\n',encoding='ascii')
