#pragma once
// Optional bounded timing of private model pass including history copies.
// No CPU waits, no clocks inferred from other frames, no game authorization.
#include "runway-d3d12-identity.h"
#include <cstdint>
#include <cmath>
#include <cstring>
#include <vector>
#include <utility>
namespace realism::runway {
struct GpuCost {
 UINT64 nativeFrame=0,ticks=0,frequency=0;
 double milliseconds=0;
 bool valid=false;
};
inline GpuCost DecodeCost(UINT64 frame,UINT64 begin,UINT64 end,UINT64 frequency,UINT64 submissions) noexcept {
 GpuCost out{};
 if(submissions!=1||!frequency||end<=begin)return out;
 const auto ticks=end-begin;
 const double ms=1000.0*double(ticks)/double(frequency);
 if(!std::isfinite(ms)||ms<=0||ms>10000)return out;
 out.nativeFrame=frame;out.ticks=ticks;out.frequency=frequency;out.milliseconds=ms;out.valid=true;
 return out;
}
class GpuTiming {
 ComPtr<ID3D12QueryHeap> heap_;
 ComPtr<ID3D12Resource> read_;
 UINT64 frame_=0,frequency_=0;
public:
 bool Ready()const noexcept{return heap_&&read_;}
 bool Prepare(ID3D12Device* d,UINT64 frame) noexcept {
    if(!d||heap_||read_)return false;
    D3D12_QUERY_HEAP_DESC q{};q.Type=D3D12_QUERY_HEAP_TYPE_TIMESTAMP;q.Count=2;
    ComPtr<ID3D12QueryHeap> heap;
    if(FAILED(d->CreateQueryHeap(&q,IID_PPV_ARGS(&heap))))return false;
    D3D12_HEAP_PROPERTIES h{};h.Type=D3D12_HEAP_TYPE_READBACK;h.CreationNodeMask=h.VisibleNodeMask=1;
    D3D12_RESOURCE_DESC r{};r.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;r.Width=16;
    r.Height=1;r.DepthOrArraySize=1;r.MipLevels=1;r.SampleDesc.Count=1;r.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
    ComPtr<ID3D12Resource> read;
    if(FAILED(d->CreateCommittedResource(&h,D3D12_HEAP_FLAG_NONE,&r,D3D12_RESOURCE_STATE_COPY_DEST,nullptr,IID_PPV_ARGS(&read))))return false;
    heap_=std::move(heap);read_=std::move(read);frame_=frame;return true;
 }
 bool Retain(std::vector<ComPtr<IUnknown>>& out)const {
    if(!Ready())return false;
    try{ComPtr<IUnknown> a=heap_.Get(),b=read_.Get();out.push_back(a);out.push_back(b);return true;}
    catch(...){return false;}
 }
 void Begin(ID3D12GraphicsCommandList* l)const noexcept {l->EndQuery(heap_.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0);}
 void End(ID3D12GraphicsCommandList* l)const noexcept {
    l->EndQuery(heap_.Get(),D3D12_QUERY_TYPE_TIMESTAMP,1);
    l->ResolveQueryData(heap_.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0,2,read_.Get(),0);
 }
 void Submitted(ID3D12CommandQueue* q,UINT64 submissions)noexcept{
    if(!Ready())return;
    if(submissions!=1||!q||FAILED(q->GetTimestampFrequency(&frequency_)))frequency_=0;
 }
 // Only after actual slot retirement. Repeated execution is not one frame.
 GpuCost Finish(UINT64 submissions)noexcept{
    GpuCost cost{};
    if(Ready()&&frequency_&&submissions==1){
       D3D12_RANGE readRange{0,16};void* ptr=nullptr;
       if(SUCCEEDED(read_->Map(0,&readRange,&ptr))){
          if(ptr){UINT64 pair[2];std::memcpy(pair,ptr,sizeof(pair));cost=DecodeCost(frame_,pair[0],pair[1],frequency_,submissions);}
          D3D12_RANGE none{0,0};read_->Unmap(0,&none);
       }
    }
    *this=GpuTiming{};return cost;
 }
};
}
