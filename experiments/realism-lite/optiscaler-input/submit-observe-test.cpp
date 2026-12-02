// Real WARP queue and list. Observer never inserts or changes GPU commands.
#include "RealismSubmitObserve.h"
#include <dxgi1_6.h>
#include <stdexcept>
#include <iostream>
using namespace RealismSubmitObserve;
void req(bool ok){if(!ok)throw std::runtime_error("observer assertion");}
int main(){try{
    ComPtr<IDXGIFactory4> factory;req(SUCCEEDED(CreateDXGIFactory1(IID_PPV_ARGS(&factory))));
    ComPtr<IDXGIAdapter> warp;req(SUCCEEDED(factory->EnumWarpAdapter(IID_PPV_ARGS(&warp))));
    ComPtr<ID3D12Device> d;req(SUCCEEDED(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&d))));
    D3D12_COMMAND_QUEUE_DESC desc{};desc.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;
    ComPtr<ID3D12CommandQueue> q;req(SUCCEEDED(d->CreateCommandQueue(&desc,IID_PPV_ARGS(&q))));
    ComPtr<ID3D12CommandAllocator> al;req(SUCCEEDED(d->CreateCommandAllocator(desc.Type,IID_PPV_ARGS(&al))));
    ComPtr<ID3D12GraphicsCommandList> l;req(SUCCEEDED(d->CreateCommandList(0,desc.Type,al.Get(),nullptr,IID_PPV_ARGS(&l))));
    Observer o;ID3D12CommandList* batch[]={l.Get()};
    req(o.Arm(l.Get(),42,10000));auto hr=l->Close();req(SUCCEEDED(hr));o.Close(l.Get(),hr,10001);
    q->ExecuteCommandLists(1,batch);auto a=o.Execute(q.Get(),1,batch,10002);
    req(a.result==Result::Matched&&a.featureFrame==42&&a.batch==1&&a.direct&&a.sameDevice);
    req(o.Execute(q.Get(),1,batch,10003).result==Result::Ignored);
    req(!o.Arm(l.Get(),43,10004));
    // The following tests deliberately exercise observer inputs only; no
    // invalid/duplicate command list submissions are sent to the real GPU.
    Observer missing;req(missing.Arm(l.Get(),0,1));req(missing.Execute(q.Get(),1,batch,2).result==Result::Denied);
    Observer failed;req(failed.Arm(l.Get(),0,1));failed.Close(l.Get(),E_FAIL,2);req(failed.Execute(q.Get(),1,batch,3).result==Result::Ignored);
    Observer duplicate;req(duplicate.Arm(l.Get(),0,1));duplicate.Close(l.Get(),S_OK,2);
    ID3D12CommandList* repeated[]={l.Get(),l.Get()};req(duplicate.Execute(q.Get(),2,repeated,3).result==Result::Denied);
    Observer ambiguous;req(ambiguous.Arm(l.Get(),0,1));req(!ambiguous.Arm(l.Get(),1,2));req(ambiguous.Execute(q.Get(),1,batch,3).result==Result::Ignored);
    Observer stale;req(stale.Arm(l.Get(),0,1));stale.Close(l.Get(),S_OK,1002);req(stale.Execute(q.Get(),1,batch,1003).result==Result::Ignored);
    Observer cleared;req(cleared.Arm(l.Get(),0,1));cleared.Invalidate();req(cleared.Execute(q.Get(),1,batch,2).result==Result::Ignored);
    ComPtr<ID3D12Fence> fence;req(SUCCEEDED(d->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence))));req(SUCCEEDED(q->Signal(fence.Get(),1)));
    HANDLE e=CreateEventW(nullptr,FALSE,FALSE,nullptr);req(e!=nullptr);req(SUCCEEDED(fence->SetEventOnCompletion(1,e)));
    DWORD wait=WaitForSingleObject(e,30000);CloseHandle(e);req(wait==WAIT_OBJECT_0);
    req(SUCCEEDED(d->GetDeviceRemovedReason()));
    std::cout<<"PASS: actual WARP submission matched, six ambiguous/failed/stale observations denied; no active GPU work in observer\n";
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
