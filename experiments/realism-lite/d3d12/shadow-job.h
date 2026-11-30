#pragma once
// One-shot diagnostic on an explicitly verified direct queue. No pixel readback.
// Owner MUST retain this job until Poll() returns true, including signal failure.
// The caller serializes submission with the swapchain lifecycle.
#include "shadow-record.h"
#include <memory>
namespace realism {
class ShadowJob {
    ComPtr<ID3D12Device> device_;
    ComPtr<ID3D12Resource> source_;
    ComPtr<ID3D12CommandQueue> queue_;
    ComPtr<ID3D12CommandAllocator> allocator_;
    ComPtr<ID3D12GraphicsCommandList> list_;
    ComPtr<ID3D12Fence> fence_;
    std::unique_ptr<ShadowRecord> recorder_;
    bool submitted_=false,signaled_=false;
public:
    ShadowJob(ID3D12CommandQueue* queue,ID3D12Resource* source):source_(source),queue_(queue){
        if(!queue||!source||queue->GetDesc().Type!=D3D12_COMMAND_LIST_TYPE_DIRECT)
            throw std::invalid_argument("shadow direct queue required");
        Check(queue->GetDevice(IID_PPV_ARGS(&device_)));
        Check(device_->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&allocator_)));
        Check(device_->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,allocator_.Get(),nullptr,IID_PPV_ARGS(&list_)));
        Check(device_->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence_)));
        recorder_=std::make_unique<ShadowRecord>(device_.Get(),source->GetDesc());
    }
    ShadowJob(const ShadowJob&)=delete;ShadowJob& operator=(const ShadowJob&)=delete;
    bool Submit(bool presentVerified,bool sdrVerified){
        if(submitted_||!recorder_->Record(list_.Get(),source_.Get(),presentVerified,sdrVerified))return false;
        Check(list_->Close());
        ID3D12CommandList* lists[]={list_.Get()};
        submitted_=true;
        queue_->ExecuteCommandLists(1,lists);
        signaled_=SUCCEEDED(queue_->Signal(fence_.Get(),1));
        return true; // work may be queued even when signal failed
    }
    bool Poll(){
        if(!submitted_)return true;
        if(FAILED(device_->GetDeviceRemovedReason()))return true;
        // A failed signal does not mean the queued work was cancelled. Retry
        // the same private fence on the same queue; release only on completion.
        if(!signaled_)signaled_=SUCCEEDED(queue_->Signal(fence_.Get(),1));
        auto value=fence_->GetCompletedValue();
        return signaled_&&value!=UINT64_MAX&&value>=1;
    }
    bool CompletedNormally()const{return submitted_&&signaled_&&SUCCEEDED(device_->GetDeviceRemovedReason())&&fence_->GetCompletedValue()==1;}
    bool Submitted()const{return submitted_;}
    bool Signaled()const{return signaled_;}
};
}
