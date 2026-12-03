// Real WARP queue; repeated execution after completion, reset-gated retirement.
// Negative tests never submit an invalid batch to the actual GPU.
#include "runway-late-slot.h"
#include <dxgi1_6.h>
#include <iostream>
#include <stdexcept>
using namespace realism::runway;
void req(bool ok){if(!ok)throw std::runtime_error("late slot assertion");}
struct Owner{
 ComPtr<ID3D12Device> d;ComPtr<ID3D12CommandQueue> q,other;
 ComPtr<ID3D12CommandAllocator> al,al2;
 ComPtr<ID3D12GraphicsCommandList> l;
 ComPtr<ID3D12Fence> completion;UINT64 value=0;
 Owner(){
    ComPtr<IDXGIFactory4> f;req(SUCCEEDED(CreateDXGIFactory1(IID_PPV_ARGS(&f))));
    ComPtr<IDXGIAdapter> warp;req(SUCCEEDED(f->EnumWarpAdapter(IID_PPV_ARGS(&warp))));
    req(SUCCEEDED(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&d))));
    D3D12_COMMAND_QUEUE_DESC desc{};desc.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;
    req(SUCCEEDED(d->CreateCommandQueue(&desc,IID_PPV_ARGS(&q))));
    req(SUCCEEDED(d->CreateCommandQueue(&desc,IID_PPV_ARGS(&other))));
    req(SUCCEEDED(d->CreateCommandAllocator(desc.Type,IID_PPV_ARGS(&al))));
    req(SUCCEEDED(d->CreateCommandAllocator(desc.Type,IID_PPV_ARGS(&al2))));
    req(SUCCEEDED(d->CreateCommandList(0,desc.Type,al.Get(),nullptr,IID_PPV_ARGS(&l))));
    req(SUCCEEDED(d->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&completion))));
 }
 void wait(){
    req(SUCCEEDED(q->Signal(completion.Get(),++value)));
    HANDLE e=CreateEventW(nullptr,FALSE,FALSE,nullptr);req(e!=nullptr);
    req(SUCCEEDED(completion->SetEventOnCompletion(value,e)));
    DWORD result=WaitForSingleObject(e,30000);CloseHandle(e);req(result==WAIT_OBJECT_0);
 }
};
int main(){try{
 Owner a;
 Evidence proof{};proof.preUI=proof.native=proof.encoding=proof.projection=proof.motion=proof.states=proof.ownership=proof.history=proof.externalFGOff=true;
 std::vector<ComPtr<IUnknown>> deps;ComPtr<IUnknown> id;req(SUCCEEDED(a.al.As(&id)));deps.push_back(id);
 LateSlot slot;auto missing=proof;missing.ownership=false;
 req(!slot.Reserve(a.d.Get(),a.l.Get(),1,0,missing,deps));
 req(slot.Reserve(a.d.Get(),a.l.Get(),1,0,proof,deps));
 req(!slot.Reserve(a.d.Get(),a.l.Get(),2,1,proof,deps));
 req(!slot.Retire());
 auto hr=a.l->Close();req(SUCCEEDED(hr));req(slot.Closed(a.l.Get(),1,hr));
 ID3D12CommandList* batch[]={a.l.Get()};
 a.q->ExecuteCommandLists(1,batch);req(slot.AfterExecute(a.q.Get(),1,batch,1));a.wait();
 req(slot.Submissions()==1&&!slot.Retire()&&slot.Busy());
 a.q->ExecuteCommandLists(1,batch);req(slot.AfterExecute(a.q.Get(),1,batch,1));a.wait();
 req(slot.Submissions()==2&&!slot.Retire()&&slot.Busy());
 hr=a.l->Reset(a.al2.Get(),nullptr);req(SUCCEEDED(hr));
 req(slot.ResetObserved(a.l.Get(),1,hr));req(slot.Retire()&&!slot.Busy());
 req(!slot.Reserve(a.d.Get(),a.l.Get(),1,0,proof,deps));
 req(slot.Reserve(a.d.Get(),a.l.Get(),2,1,proof,deps));
 hr=a.l->Close();req(SUCCEEDED(hr));req(slot.Closed(a.l.Get(),2,hr));
 // Place a real queue wait ahead of the submitted list; completion cannot
 // advance before the separate gate is released. Never block in the slot.
 ComPtr<ID3D12Fence> gate;req(SUCCEEDED(a.d->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&gate))));
 req(SUCCEEDED(a.q->Wait(gate.Get(),1)));
 a.q->ExecuteCommandLists(1,batch);req(slot.AfterExecute(a.q.Get(),1,batch,2));
 req(SUCCEEDED(a.al->Reset()));
 hr=a.l->Reset(a.al.Get(),nullptr);req(SUCCEEDED(hr));req(slot.ResetObserved(a.l.Get(),2,hr));
 bool pending=!slot.Retire()&&slot.Busy();
 req(SUCCEEDED(gate->Signal(1)));a.wait();
 req(pending&&slot.Retire()&&!slot.Busy());
 req(SUCCEEDED(a.d->GetDeviceRemovedReason()));
 // Exercise negative lifecycle notifications in isolated bounded slots.
 LateSlot wrong;req(wrong.Reserve(a.d.Get(),a.l.Get(),3,2,proof,deps));
 hr=a.l->Close();req(SUCCEEDED(hr));req(wrong.Closed(a.l.Get(),3,hr));
 a.q->ExecuteCommandLists(1,batch);req(wrong.AfterExecute(a.q.Get(),1,batch,3));a.wait();
 req(!wrong.AfterExecute(a.other.Get(),1,batch,3)&&wrong.Poisoned()&&!wrong.Retire());
 LateSlot ambiguous;req(ambiguous.Reserve(a.d.Get(),a.l.Get(),4,3,proof,deps));
 req(ambiguous.Closed(a.l.Get(),4,S_OK));
 ID3D12CommandList* twice[]={a.l.Get(),a.l.Get()};
 req(!ambiguous.AfterExecute(a.q.Get(),2,twice,4)&&ambiguous.Poisoned());
 LateSlot stale;req(stale.Reserve(a.d.Get(),a.l.Get(),5,4,proof,deps));
 req(stale.Closed(a.l.Get(),5,S_OK));
 req(!stale.AfterExecute(a.q.Get(),1,batch,4)&&stale.Poisoned());
 // Quarantine must remain sticky even if a later apparently valid receipt
 // arrives. These synthetic notifications never submit an invalid batch.
 LateSlot quarantined;req(quarantined.Reserve(a.d.Get(),a.l.Get(),6,5,proof,deps));
 req(quarantined.Closed(a.l.Get(),6,S_OK));
 a.q->ExecuteCommandLists(1,batch);req(quarantined.AfterExecute(a.q.Get(),1,batch,6));a.wait();
 quarantined.Quarantine();
 req(quarantined.Poisoned()&&quarantined.Busy());
 hr=a.l->Reset(a.al.Get(),nullptr);req(SUCCEEDED(hr));
 req(!quarantined.ResetObserved(a.l.Get(),6,hr)&&!quarantined.Retire());
 req(!quarantined.Reserve(a.d.Get(),a.l.Get(),7,6,proof,deps));
 std::cout<<"PASS: explicit quarantine retains dependencies despite later successful reset and completed fence\n";
 std::cout<<"PASS: actual late queue binding, repeated execution, reset plus fence retirement, pending GPU gate and poisoned wrong/duplicate/stale notifications\n";
 return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
