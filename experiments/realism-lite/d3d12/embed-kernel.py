"""Embed exact shader bytecode and frozen 375-float model at build time."""
import json,struct,math,hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
model=json.loads((root/'../teacher/student-v054.json').read_text())
w=model['weights']
assert model['parameters']==375 and len(w)==375 and all(math.isfinite(x) for x in w)
items={'model':struct.pack('<375f',*w)}
for name in ('area','infer','composite','hdr_area','hdr_composite','presentation_preview','scrgb_presentation','pq_model_area','pq_model_presentation'):
    data=(root/'build'/f'{name}.dxbc').read_bytes()
    assert data[:4]==b'DXBC' and 32<=len(data)<=1024*1024
    items[name]=data
parts=['#pragma once','// Generated: exact original model and compiled DXBC; do not edit.','namespace realism::embedded {']
for name,data in items.items():
    parts.append('// SHA256 '+hashlib.sha256(data).hexdigest())
    parts.append('inline constexpr unsigned char '+name+'[] = {')
    for i in range(0,len(data),24):
        parts.append('    '+','.join(str(x) for x in data[i:i+24])+',')
    parts.append('};')
parts.append('}')
(root/'build/embedded-kernel.h').write_text('\n'.join(parts)+'\n',encoding='ascii')
print('embedded_kernel_blobs='+str(len(items)))
