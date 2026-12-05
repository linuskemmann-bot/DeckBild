// SPDX-License-Identifier: GPL-3.0-or-later
// Passive observation only. The tracked values cannot authorize recording:
// bundles, indirect execution, descriptor mutation and resource lifetime may
// not be covered by the existing upstream hooks. Never Seal or Replay here.
#pragma once
#include "RealismSubmitObserve.h"
#include "runway-host-restore.h"
#include <array>
#include <climits>
namespace RealismBindingObserve {
using realism::runway::HostRestore;
using Microsoft::WRL::ComPtr;
using K=HostRestore::Kind;
struct Layout {
 std::array<HostRestore::Param,64> params{};
 UINT count=0;bool valid=false;
};
inline Layout Parse(const D3D12_VERSIONED_ROOT_SIGNATURE_DESC& v) noexcept{
 Layout result;
 // Only exact known versions. No direct heap indexing or local raytracing roots.
 auto parse=[&](const auto& desc){
    constexpr UINT unsupported=0x80u|0x400u|0x800u;
    if((UINT(desc.Flags)&unsupported)||desc.NumParameters>64||
       (desc.NumParameters&&!desc.pParameters))return;
    UINT cost=0;
    for(UINT i=0;i<desc.NumParameters;i++){
       const auto& p=desc.pParameters[i];auto& r=result.params[i];UINT add=0;
       switch(p.ParameterType){
       case D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS:r={K::Constants,p.Constants.Num32BitValues};add=r.words;if(!add)return;break;
       case D3D12_ROOT_PARAMETER_TYPE_CBV:r={K::CBV,0};add=2;break;
       case D3D12_ROOT_PARAMETER_TYPE_SRV:r={K::SRV,0};add=2;break;
       case D3D12_ROOT_PARAMETER_TYPE_UAV:r={K::UAV,0};add=2;break;
       case D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE:{
          auto& t=p.DescriptorTable;if(!t.NumDescriptorRanges||t.NumDescriptorRanges>64||!t.pDescriptorRanges)return;
          bool sampler=t.pDescriptorRanges[0].RangeType==D3D12_DESCRIPTOR_RANGE_TYPE_SAMPLER;
          UINT64 end=0,extent=0;bool bounded=true;
          for(UINT j=0;j<t.NumDescriptorRanges;j++){
             auto& x=t.pDescriptorRanges[j];
             if(!x.NumDescriptors||x.NumDescriptors==UINT_MAX||
                (x.RangeType==D3D12_DESCRIPTOR_RANGE_TYPE_SAMPLER)!=sampler)return;
             UINT64 start=x.OffsetInDescriptorsFromTableStart==D3D12_DESCRIPTOR_RANGE_OFFSET_APPEND?end:x.OffsetInDescriptorsFromTableStart;
             end=start+x.NumDescriptors;if(end>4096)bounded=false;
             if(end>extent)extent=end;
          }
          // Preserve passive observation even for a very large range.
          // Zero extent is deliberately inadmissible for the alpha lease.
          r={K::Table,0,sampler?D3D12_DESCRIPTOR_HEAP_TYPE_SAMPLER:D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV,bounded?UINT(extent):0u};add=1;break;
       }
       default:return;
       }
       if(add>64-cost)return;cost+=add;
    }
    result.count=desc.NumParameters;result.valid=true;
 };
 if(v.Version==D3D_ROOT_SIGNATURE_VERSION_1_0)parse(v.Desc_1_0);
 else if(v.Version==D3D_ROOT_SIGNATURE_VERSION_1_1)parse(v.Desc_1_1);
 else if(v.Version==D3D_ROOT_SIGNATURE_VERSION_1_2)parse(v.Desc_1_2);
 return result;
}
// Diagnostic reasons never authorize Seal or Replay. Preserve the first
// failed observation rather than silently dropping the entire generation.
enum class BindingFailure:UINT {None=0,MissingList=1,Reset=2,Pipeline=3,Heaps=4,UnknownRoot=5,Root=6,Constants=7,Address=8,Invalidated=9};
struct Report {bool sampled=false,observed=false,complete=false;UINT64 generation=0;BindingFailure failure=BindingFailure::None;UINT mask=0;};
class Journal {
 struct Root {ComPtr<IUnknown> id;Layout layout;};
 struct Entry {ComPtr<IUnknown> id;HostRestore state;UINT64 generation=0,last=0;bool open=false;BindingFailure failure=BindingFailure::None;};
 std::mutex lock_;
 std::array<Root,128> roots_{};
 std::array<Entry,8> entries_{};
 UINT next_=0;UINT64 serial_=0,lastSample_=0,lastProviderSample_=0,providerSequence_=0;
 static constexpr UINT64 TTL=10000,Interval=5000;
 void expire(UINT64 now)noexcept{
    for(auto& e:entries_)if(e.id&&(now<e.last||now-e.last>TTL))e=Entry{};
 }
 Entry* find(IUnknown* id)noexcept{
    if(id)for(auto& e:entries_)if(e.id.Get()==id)return &e;return nullptr;
 }
 template<class Fn>void change(ID3D12GraphicsCommandList* l,UINT64 now,BindingFailure why,Fn f)noexcept{
    auto id=RealismSubmitObserve::Identity(l);if(!id)return;
    std::scoped_lock lock(lock_);expire(now);auto* e=find(id.Get());
    if(!e||!e->open)return;
    e->last=now;
    if(!f(*e)){e->open=false;if(e->failure==BindingFailure::None)e->failure=why;}
 }
public:
 void Created(ID3D12RootSignature* s,const Layout& layout)noexcept{
    auto id=RealismSubmitObserve::Identity(s);if(!id||!layout.valid)return;
    std::scoped_lock lock(lock_);
    for(auto& r:roots_)if(r.id.Get()==id.Get()){r.layout=layout;return;}
    roots_[next_]={id,layout};next_=(next_+1)%roots_.size();
 }
 void Reset(ID3D12GraphicsCommandList* l,ID3D12PipelineState* p,HRESULT hr,UINT64 now)noexcept{
    if(!l||l->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT)return;
    auto id=RealismSubmitObserve::Identity(l);if(!id)return;
    std::scoped_lock lock(lock_);expire(now);auto* e=find(id.Get());
    if(e)*e=Entry{};
    if(FAILED(hr)||serial_==UINT64_MAX)return;
    if(!e)for(auto& x:entries_)if(!x.id){e=&x;break;}
    if(!e)return;ComPtr<ID3D12Device> d;
    if(FAILED(l->GetDevice(IID_PPV_ARGS(&d)))||!d)return;
    e->id=id;e->generation=++serial_;e->last=now;
    e->open=e->state.Begin(d.Get(),l,e->generation);
    if(!e->open)e->failure=BindingFailure::Reset;
    if(p&&e->open&&!e->state.Pipeline(e->generation,p)){e->open=false;e->failure=BindingFailure::Pipeline;}
 }
 void Close(ID3D12GraphicsCommandList* l)noexcept{
    auto id=RealismSubmitObserve::Identity(l);if(!id)return;
    std::scoped_lock lock(lock_);if(auto* e=find(id.Get()))*e=Entry{};
 }
 void Pipeline(ID3D12GraphicsCommandList* l,ID3D12PipelineState* p,UINT64 now)noexcept{
    change(l,now,BindingFailure::Pipeline,[&](Entry& e){return e.state.Pipeline(e.generation,p);});
 }
 void Heaps(ID3D12GraphicsCommandList* l,UINT n,ID3D12DescriptorHeap* const* h,UINT64 now)noexcept{
    change(l,now,BindingFailure::Heaps,[&](Entry& e){return e.state.Heaps(e.generation,n,h);});
 }
 void Signature(ID3D12GraphicsCommandList* l,bool compute,ID3D12RootSignature* s,UINT64 now)noexcept{
    auto id=RealismSubmitObserve::Identity(s);
    change(l,now,BindingFailure::Root,[&](Entry& e){
       if(id)for(auto& r:roots_)if(r.id.Get()==id.Get())return e.state.Signature(e.generation,compute,s,r.layout.params.data(),r.layout.count);
       e.failure=BindingFailure::UnknownRoot;return false;
    });
 }
 void Constants(ID3D12GraphicsCommandList* l,bool c,UINT i,UINT offset,UINT n,const UINT* values,UINT64 now)noexcept{
    change(l,now,BindingFailure::Constants,[&](Entry& e){return e.state.Constants(e.generation,c,i,offset,n,values);});
 }
 void Address(ID3D12GraphicsCommandList* l,bool c,UINT i,K k,UINT64 v,UINT64 now)noexcept{
    change(l,now,BindingFailure::Address,[&](Entry& e){return e.state.Address(e.generation,c,i,k,v);});
 }
 Report Inspect(ID3D12GraphicsCommandList* l,UINT64 now,bool provider=false,UINT64* sequence=nullptr)noexcept{
    auto id=RealismSubmitObserve::Identity(l);
    std::scoped_lock lock(lock_);expire(now);
    auto& last=provider?lastProviderSample_:lastSample_;
    if(last&&(now<last||now-last<Interval))return {};
    if(provider&&providerSequence_==UINT64_MAX)return {};
    last=now;
    if(provider){++providerSequence_;if(sequence)*sequence=providerSequence_;}
    auto* e=find(id.Get());
    return {true,e&&e->open,e&&e->open&&e->state.BindingsKnown(e->generation),e?e->generation:0,e?e->failure:BindingFailure::MissingList,e?e->state.DiagnosticMask(e->generation):0};
 }
 // An unobserved upscaler interval or teardown may invalidate actual state.
 void ClearLists()noexcept{std::scoped_lock lock(lock_);for(auto& e:entries_)e=Entry{};}
 void Clear()noexcept{std::scoped_lock lock(lock_);for(auto& e:entries_)e=Entry{};for(auto& r:roots_)r=Root{};next_=0;}
};
inline Journal& State(){static auto* j=new Journal;return *j;}
inline bool Enabled()noexcept{return RealismSubmitObserve::Enabled();}
template<class Fn>void Observe(Fn f)noexcept{if(Enabled())try{f(State());}catch(...){}}
template<class Log>void Inspect(ID3D12GraphicsCommandList* l,UINT64 frame,Log log)noexcept{
 Observe([&](Journal& j){
    auto r=j.Inspect(l,GetTickCount64());if(!r.sampled)return;
    char line[384]{};
    auto n=snprintf(line,sizeof(line),"stage=fsr_host_bindings feature_frame=%llu binding_generation=%llu reset_observed=%u bindings_known=%u owner_verified=0 lifetime_verified=0 restore_verified=0 execution=0",static_cast<unsigned long long>(frame),static_cast<unsigned long long>(r.generation),unsigned(r.observed),unsigned(r.complete));
    if(n>0&&n<static_cast<int>(sizeof(line)))log(line);
    n=snprintf(line,sizeof(line),"stage=fsr_host_binding_detail feature_frame=%llu binding_generation=%llu reason=%u mask=%u",
       static_cast<unsigned long long>(frame),static_cast<unsigned long long>(r.generation),unsigned(r.failure),r.mask);
    if(n>0&&n<static_cast<int>(sizeof(line)))log(line);
 });
}
// Separate bounded sample clock at the common provider boundary. Feature
// observations cannot consume this sample, and no feature-frame ID is inferred.
template<class Log>void InspectProvider(ID3D12GraphicsCommandList* l,Log log)noexcept{
 Observe([&](Journal& j){
    UINT64 seq=0;auto r=j.Inspect(l,GetTickCount64(),true,&seq);
    if(!r.sampled)return;
    char line[384]{};
    auto n=snprintf(line,sizeof(line),"stage=fsr_provider_binding_probe sequence=%llu binding_generation=%llu reset_observed=%u bindings_known=%u reason=%u mask=%u owner_verified=0 lifetime_verified=0 restore_verified=0 execution=0",
      static_cast<unsigned long long>(seq),static_cast<unsigned long long>(r.generation),unsigned(r.observed),unsigned(r.complete),unsigned(r.failure),r.mask);
    if(n>0&&n<static_cast<int>(sizeof(line)))log(line);
 });
}
}
