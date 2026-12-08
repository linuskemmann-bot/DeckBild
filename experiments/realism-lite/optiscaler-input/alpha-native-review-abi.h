#pragma once
// REVIEW BUILD ONLY. Flat ABI for an independent, controlled renderer.
// Not a game activation interface and never included in a release build.
#include <d3d12.h>
#include <ffx_upscale.h>
#include <cstdint>
namespace alpha_review {
enum : UINT {Open=1,Dispatch=2,Closed=3,Executed=4,Reset=5,Retire=6,Dispose=7,FixtureCombinedRead=8};
// Explicit stable review-only route codes, independent of internal enum order.
enum : UINT {RouteUnknown=0, RouteDisabled=1, RouteBudget=2, RouteNeural=3, RouteOther=4};
struct Packet {
 UINT size=sizeof(Packet),op=0;
 void* session=nullptr;
 ID3D12Device* device=nullptr;
 ffxContext* context=nullptr;
 const ffxDispatchDescUpscale* frame=nullptr;
 ID3D12GraphicsCommandList* list=nullptr;
 ID3D12CommandQueue* queue=nullptr;
 ID3D12PipelineState* pipeline=nullptr;
 ID3D12RootSignature* compute=nullptr;
 ID3D12RootSignature* graphics=nullptr;
 ID3D12DescriptorHeap* heap=nullptr;
 ID3D12Resource* srv=nullptr;
 ID3D12Resource* uav=nullptr;
 UINT64 srvHandle=0,uavHandle=0,generation=0,nativeFrame=0;
 UINT width=0,height=0,enable=0,probe=0,loadKnown=0;
 double gpuPercent=0;
 UINT64 loadFrame=0;
 HRESULT status=S_OK;
 UINT count=0;
 ID3D12CommandList* const* batch=nullptr;
 UINT result=0,recorded=0,restored=0,fault=0,busy=0,costValid=0,route=RouteUnknown;
 double costMs=0;
 UINT64 costFrame=0;
};
using Call=UINT (WINAPI*)(Packet*);
}
