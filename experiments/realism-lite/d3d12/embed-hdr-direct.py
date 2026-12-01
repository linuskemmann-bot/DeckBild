"""Frozen direct HDR candidate for isolated GPU test only."""
import hashlib,json,math,struct,sys,zipfile
from pathlib import Path
b=Path(__file__).resolve().parent/'build'
with zipfile.ZipFile(sys.argv[1]) as z:
    suffix='axial_0.12_2053.json'
    reports=[n for n in z.namelist() if n=='report.json' or n.endswith('/report.json')]
    assert len(reports)==1
    r=json.loads(z.read(reports[0]))
    assert r['selected_by_validation']=='axial_0.12_2053' and r['decisions']['axial_0.12_2053']['development_gate']
    names=[n for n in z.namelist() if n==suffix or n.endswith('/'+suffix)]
    assert len(names)==1
    m=json.loads(z.read(names[0]))
assert m['encoding']=='scRGB' and m['cap']==.12 and m['runtime_approved'] is False and m['output']=='direct_linear_gain' and m['receptive_field']=='axial'
w=struct.pack('<375f',*m['weights'])
assert all(math.isfinite(x) for x in struct.unpack('<375f',w))
assert hashlib.sha256(w).hexdigest()==m['sha256']=='fd70aa9af297b8ed9016585f40f2b74d02aa4698350327a9a21a74740f41782f'
f=struct.unpack('<375f',w)
assert f[336:348]==f[348:360]==f[360:372] and f[372]==f[373]==f[374]
print('hdr_direct_model_sha256='+m['sha256'])
items={'weights':w}
for n in ('hdr_direct_infer','hdr_direct_scrgb','hdr_direct_pq'):
    d=(b/(n+'.dxbc')).read_bytes()
    assert d[:4]==b'DXBC' and 32<=len(d)<=1024*1024
    items[n]=d
lines=['#pragma once','namespace realism::hdr_direct {']
for n,d in items.items():
    lines+=['// SHA256 '+hashlib.sha256(d).hexdigest(),'inline constexpr unsigned char '+n+'[] = {']
    lines+=['    '+','.join(map(str,d[i:i+24]))+',' for i in range(0,len(d),24)]
    lines+=['};']
lines+=['}']
(b/'embedded-hdr-direct.h').write_text('\n'.join(lines)+'\n',encoding='ascii')
