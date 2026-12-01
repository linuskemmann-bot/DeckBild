"""Build the isolated candidate header only from the pinned validated model."""
from pathlib import Path
import hashlib,struct,math
root=Path(__file__).resolve().parent
b=root/'build'
w=(b/'candidate/candidate.bin').read_bytes()
assert len(w)==1500 and all(math.isfinite(x) for x in struct.unpack('<375f',w))
assert hashlib.sha256(w).hexdigest()=='09e403fb1362bf742f32ce96c5d960626c03760789fd18a9afa54f40d2e3ef38'
items={'weights':w}
for n in ('axial_infer','axial_presentation'):
    d=(b/(n+'.dxbc')).read_bytes()
    assert d[:4]==b'DXBC' and 32<=len(d)<=1024*1024
    items[n]=d
lines=['#pragma once','namespace realism::axial_candidate {']
for n,d in items.items():
    lines+=['// SHA256 '+hashlib.sha256(d).hexdigest(),'inline constexpr unsigned char '+n+'[] = {']
    lines+=['    '+','.join(map(str,d[i:i+24]))+',' for i in range(0,len(d),24)]
    lines+=['};']
lines+=['}']
(b/'embedded-axial-candidate.h').write_text('\n'.join(lines)+'\n',encoding='ascii')
