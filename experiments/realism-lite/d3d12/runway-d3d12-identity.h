#pragma once
#include <d3d12.h>
#include <wrl/client.h>
namespace realism::runway {
using Microsoft::WRL::ComPtr;
inline bool Same(IUnknown* a,IUnknown* b){
 if(!a||!b)return false;ComPtr<IUnknown>x,y;
 return SUCCEEDED(a->QueryInterface(IID_PPV_ARGS(&x)))&&SUCCEEDED(b->QueryInterface(IID_PPV_ARGS(&y)))&&x.Get()==y.Get();
}
inline bool Device(ID3D12Device* d,ID3D12DeviceChild* r){
 ComPtr<ID3D12Device> actual;return r&&SUCCEEDED(r->GetDevice(IID_PPV_ARGS(&actual)))&&Same(d,actual.Get());
}
}
