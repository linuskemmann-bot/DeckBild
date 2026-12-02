#include "RealismListLifecycle.h"
#include <dxgi1_6.h>
#include <stdexcept>
#include <iostream>
using namespace RealismListLifecycle;
void req(bool ok){if(!ok)throw std::runtime_error("lifecycle assertion");}
int main(){try{
    ComPtr<IDXGIFactory4> f;req(SUCCEEDED(CreateDXGIFactory1(IID_PPV_ARGS(&f))));
    ComPtr<IDXGIAdapter> warp;req(SUCCEEDED(f->EnumWarpAdapter(IID_PPV_ARGS(&warp))));
    ComPtr<ID3D12Device> d;req(SUCCEEDED(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&d))));
    D3D12_COMMAND_QUEUE_DESC desc{};desc.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;
    ComPtr<ID3D12CommandQueue> q,other;req(SUCCEEDED(d->CreateCommandQueue(&desc,IID_PPV_ARGS(&q))));
    req(SUCCEEDED(d->CreateCommandQueue(&desc,IID_PPV_ARGS(&other))));
    ComPtr<ID3D12CommandAllocator> al;req(SUCCEEDED(d->CreateCommandAllocator(desc.Type,IID_PPV_ARGS(&al))));
    ComPtr<ID3D12GraphicsCommandList> l;req(SUCCEEDED(d->CreateCommandList(0,desc.Type,al.Get(),nullptr,IID_PPV_ARGS(&l))));
    ComPtr<ID3D12Fence> fence;req(SUCCEEDED(d->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence))));
    UINT64 v=0;
    auto wait=[&](){req(SUCCEEDED(q->Signal(fence.Get(),++v)));HANDLE event=CreateEventW(nullptr,FALSE,FALSE,nullptr);req(event!=nullptr);
        req(SUCCEEDED(fence->SetEventOnCompletion(v,event)));auto w=WaitForSingleObject(event,30000);CloseHandle(event);req(w==WAIT_OBJECT_0);};
    auto get=[](const auto& receipts){for(const auto& r:receipts)if(r.kind!=Kind::None)return r;return Receipt{};};
    Journal j;ID3D12CommandList* batch[]={l.Get()};
    req(!j.Arm(l.Get(),0,1));
    req(SUCCEEDED(l->Close()));auto hr=l->Reset(al.Get(),nullptr);req(SUCCEEDED(hr));
    req(j.Reset(l.Get(),hr,100).kind==Kind::None);req(j.Arm(l.Get(),7,101));
    hr=l->Close();req(SUCCEEDED(hr));j.Close(l.Get(),hr,102);j.Close(l.Get(),hr,102);
    q->ExecuteCommandLists(1,batch);auto a=get(j.Execute(q.Get(),1,batch,103));wait();
    req(a.kind==Kind::FirstSubmit&&a.generation==1&&a.frame==7&&a.submissions==1);
    q->ExecuteCommandLists(1,batch);a=get(j.Execute(q.Get(),1,batch,104));wait();
    req(a.kind==Kind::RepeatSubmit&&a.generation==1&&a.submissions==2);
    req(SUCCEEDED(al->Reset()));hr=l->Reset(al.Get(),nullptr);req(SUCCEEDED(hr));a=j.Reset(l.Get(),hr,105);
    req(a.kind==Kind::ResetAfterSubmit&&a.generation==1&&a.submissions==2);
    req(j.Arm(l.Get(),8,5200));hr=l->Close();req(SUCCEEDED(hr));j.Close(l.Get(),hr,5201);
    q->ExecuteCommandLists(1,batch);a=get(j.Execute(q.Get(),1,batch,5202));wait();
    req(a.kind==Kind::FirstSubmit&&a.generation==2&&a.frame==8);
    // Negative notifications only. Do not send invalid batches to D3D12.
    req(get(j.Execute(other.Get(),1,batch,5203)).kind==Kind::Rejected);
    Journal missing;missing.Reset(l.Get(),S_OK,1);req(missing.Arm(l.Get(),0,2));req(get(missing.Execute(q.Get(),1,batch,3)).kind==Kind::Rejected);
    Journal failed;failed.Reset(l.Get(),E_FAIL,1);req(!failed.Arm(l.Get(),0,2));
    Journal duplicate;duplicate.Reset(l.Get(),S_OK,1);req(duplicate.Arm(l.Get(),0,2));duplicate.Close(l.Get(),S_OK,3);ID3D12CommandList* twice[]={l.Get(),l.Get()};req(get(duplicate.Execute(q.Get(),2,twice,4)).kind==Kind::Rejected);
    Journal stale;stale.Reset(l.Get(),S_OK,1);req(!stale.Arm(l.Get(),0,10002));
    Journal resetEarly;resetEarly.Reset(l.Get(),S_OK,1);req(resetEarly.Arm(l.Get(),0,2));req(resetEarly.Reset(l.Get(),S_OK,3).kind==Kind::Rejected);
    Journal ambiguous;ambiguous.Reset(l.Get(),S_OK,1);req(ambiguous.Arm(l.Get(),0,2));req(!ambiguous.Arm(l.Get(),1,3));req(get(ambiguous.Execute(q.Get(),1,batch,4)).kind==Kind::None);
    req(SUCCEEDED(d->GetDeviceRemovedReason()));
    std::cout<<"PASS: actual Reset/Close/Execute/repeat/Reset matched across two generations; seven ambiguous or missing lifecycle cases rejected\n";
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
