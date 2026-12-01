import json,hashlib,struct,math
from pathlib import Path
root=Path(__file__).parent
m=json.loads((root/'build/rgb_texture_guard.json').read_text())
w=struct.pack('<388f',*m['weights'])
assert m['parameters']==388 and m['rgb_only'] and m['texture_guard']
assert m['sha256']==hashlib.sha256(w).hexdigest()=='639ca9b26261cfb9b8f6e24f9f4154f39490c93ef364b81ace1df2ac5088e5ca'
assert all(math.isfinite(x) for x in m['weights'])
items={'weights':w}
for n in ('infer','composite'):
    b=(root/f'build/rgb_detail_{n}.dxbc').read_bytes()
    assert b[:4]==b'DXBC' and 32<=len(b)<=1024*1024
    items[n]=b
lines=['#pragma once','namespace realism::rgb_detail {']
for n,b in items.items():
    lines+=['// SHA256 '+hashlib.sha256(b).hexdigest(),'inline constexpr unsigned char '+n+'[] = {']
    lines+=['    '+','.join(map(str,b[i:i+24]))+',' for i in range(0,len(b),24)]
    lines+=['};']
lines+=['}']
(root/'build/embedded-rgb-detail.h').write_text('\n'.join(lines)+'\n',encoding='ascii')
