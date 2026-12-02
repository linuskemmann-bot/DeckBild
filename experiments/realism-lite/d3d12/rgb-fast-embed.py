import json,hashlib,struct,math
from pathlib import Path
root=Path(__file__).parent
m=json.loads((root/'build/rgb_texture_guard.json').read_text())
w=struct.pack('<388f',*m['weights'])
assert m['parameters']==388 and m['width']==12 and m['depth']==1 and m['factor']==2 and m['runtime_approved'] is False
assert m['sha256']==hashlib.sha256(w).hexdigest()=='5719d697ae015d1ad82398e703594028165d2954b43a9361b2d91722190ba846'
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
