"""Extract only two unmodified upstream mapping functions needed by the SDK
UI compositor. Avoid linking the entire backend (unrelated generated shader
libraries are not part of this fixture). Preserve the SDK copyright header.
"""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
src=(sdk/'Kits/FidelityFX/backend/dx12/ffx_dx12.cpp').read_text(encoding='utf-8-sig')
license=src[:src.index('#include')]
def function(signature):
    assert src.count(signature)==1,signature
    start=src.index(signature);pos=src.index('{',start);depth=0
    for i in range(pos,len(src)):
        depth+=(src[i]=='{')-(src[i]=='}')
        if depth==0:return src[start:i+1]
    raise ValueError(signature)
result=license+'\n#include "ffx_dx12.h"\n'+function('D3D12_RESOURCE_STATES ffxGetDX12StateFromResourceState(FfxApiResourceState state)')+'\n'+function('DXGI_FORMAT ffxGetDX12FormatFromSurfaceFormat(FfxApiSurfaceFormat surfaceFormat)')+'\n'
Path(sys.argv[2]).write_text(result,encoding='utf-8')
