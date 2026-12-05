#pragma once
// Owner-supplied snapshot for a verified direct command list generation.
// No discovery of game state, no hooks. Unknown layout or bindings deny replay.
// Owner serializes recording and retains all resources addressed by GPU VAs
// and descriptor tables, not only the heaps themselves.
#include "runway-d3d12-identity.h"
#include "runway-root-constants.h"
#include <vector>
namespace realism::runway {
class HostRestore {
public:
 enum class Kind {Constants,Table,CBV,SRV,UAV};
 struct Param {Kind kind=Kind::Constants;UINT words=0;D3D12_DESCRIPTOR_HEAP_TYPE heap=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV;UINT descriptors=0;};
 // An explicit renderer-owner declaration, not something inferred from a
 // GPU descriptor handle. D3D12 provides no general descriptor read API.
 // The owner must guarantee descriptor contents, including UAV counters,
 // and the resource/heap lifetimes until the submitted generation retires.
 struct TableLifetime {
    ID3D12DescriptorHeap* heap=nullptr;
    UINT64 base=0;UINT count=0;
    bool immutableUntilRetire=false;
    std::vector<ComPtr<ID3D12Resource>> resources;
 };
 struct BufferLifetime {
    ComPtr<ID3D12Resource> resource;
    UINT64 address=0,bytes=0;
    bool retainedUntilRetire=false;
 };
private:
 struct Binding {Param param{};bool known=false;UINT64 value=0;};
 struct Root {
    ComPtr<ID3D12RootSignature> sig;
    RootConstants constants;
    std::array<Binding,64> args{};
    UINT count=0;bool set=false;
 };
 ComPtr<ID3D12Device> d_;
 ComPtr<ID3D12GraphicsCommandList> list_;
 ComPtr<ID3D12PipelineState> pso_;
 std::array<ComPtr<ID3D12DescriptorHeap>,2> heaps_{};
 Root compute_,graphics_;
 UINT64 generation_=0;
 bool valid_=false,sealed_=false,heapsSet_=false;
 bool accept(UINT64 g)const noexcept{return valid_&&!sealed_&&generation_==g;}
 bool bad()noexcept{valid_=false;return false;}
 Root& root(bool compute)noexcept{return compute?compute_:graphics_;}
 const Root& root(bool compute)const noexcept{return compute?compute_:graphics_;}
 bool inHeap(D3D12_DESCRIPTOR_HEAP_TYPE type,UINT64 ptr)const noexcept{
    if(type!=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV&&type!=D3D12_DESCRIPTOR_HEAP_TYPE_SAMPLER)return false;
    auto& h=heaps_[type==D3D12_DESCRIPTOR_HEAP_TYPE_SAMPLER?1:0];
    if(!h||!ptr)return false;
    UINT64 start=h->GetGPUDescriptorHandleForHeapStart().ptr;
    auto stride=d_->GetDescriptorHandleIncrementSize(type);
    return stride&&ptr>=start&&(ptr-start)%stride==0&&(ptr-start)/stride<h->GetDesc().NumDescriptors;
 }
 bool complete(const Root& r)const noexcept{
    if(!r.set||!r.sig||!r.constants.Ready(generation_))return false;
    for(UINT i=0;i<r.count;i++){
       const auto& b=r.args[i];if(b.param.kind==Kind::Constants)continue;
       if(!b.known||!b.value)return false;
       if(b.param.kind==Kind::Table&&!inHeap(b.param.heap,b.value))return false;
    }
    return true;
 }
 void replayRoot(ID3D12GraphicsCommandList* l,const Root& r,bool compute)const noexcept{
    if(compute)l->SetComputeRootSignature(r.sig.Get());else l->SetGraphicsRootSignature(r.sig.Get());
    r.constants.Replay(generation_,[&](UINT i,UINT n,const UINT* v){
       if(compute)l->SetComputeRoot32BitConstants(i,n,v,0);else l->SetGraphicsRoot32BitConstants(i,n,v,0);
    });
    for(UINT i=0;i<r.count;i++){
       const auto& b=r.args[i];const auto v=b.value;
       switch(b.param.kind){
          case Kind::Constants:break;
          case Kind::Table:if(compute)l->SetComputeRootDescriptorTable(i,{v});else l->SetGraphicsRootDescriptorTable(i,{v});break;
          case Kind::CBV:if(compute)l->SetComputeRootConstantBufferView(i,v);else l->SetGraphicsRootConstantBufferView(i,v);break;
          case Kind::SRV:if(compute)l->SetComputeRootShaderResourceView(i,v);else l->SetGraphicsRootShaderResourceView(i,v);break;
          case Kind::UAV:if(compute)l->SetComputeRootUnorderedAccessView(i,v);else l->SetGraphicsRootUnorderedAccessView(i,v);break;
       }
    }
 }
public:
 bool Begin(ID3D12Device* d,ID3D12GraphicsCommandList* l,UINT64 generation)noexcept{
    if(valid_&&generation<=generation_)return false;
    valid_=false;sealed_=heapsSet_=false;compute_=Root{};graphics_=Root{};heaps_={};pso_.Reset();list_.Reset();d_.Reset();
    if(!d||!l||!generation||generation<=generation_||!Device(d,l)||l->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT||FAILED(d->GetDeviceRemovedReason()))return false;
    d_=d;list_=l;generation_=generation;valid_=true;return true;
 }
 bool Pipeline(UINT64 g,ID3D12PipelineState* p)noexcept{
    if(!accept(g)||!Device(d_.Get(),p))return bad();pso_=p;return true;
 }
 bool Heaps(UINT64 g,UINT count,ID3D12DescriptorHeap* const* h)noexcept{
    if(!accept(g)||count>2||(count&&!h))return bad();
    std::array<ComPtr<ID3D12DescriptorHeap>,2> next{};
    for(UINT i=0;i<count;i++){
       if(!Device(d_.Get(),h[i]))return bad();auto desc=h[i]->GetDesc();
       if(desc.Flags!=D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE||
          (desc.Type!=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV&&desc.Type!=D3D12_DESCRIPTOR_HEAP_TYPE_SAMPLER))return bad();
       UINT k=desc.Type==D3D12_DESCRIPTOR_HEAP_TYPE_SAMPLER?1:0;if(next[k])return bad();next[k]=h[i];
    }
    // A changed heap invalidates previously bound tables for both stages.
    if(!heapsSet_||next[0].Get()!=heaps_[0].Get()||next[1].Get()!=heaps_[1].Get())
       for(auto* r:{&compute_,&graphics_})for(UINT i=0;i<r->count;i++)if(r->args[i].param.kind==Kind::Table)r->args[i].known=false;
    heaps_=next;heapsSet_=true;return true;
 }
 bool Signature(UINT64 g,bool compute,ID3D12RootSignature* sig,const Param* params,UINT count)noexcept{
    if(!accept(g)||!Device(d_.Get(),sig)||count>64||(count&&!params))return bad();
    auto& r=root(compute);
    if(r.set&&Same(r.sig.Get(),sig)){
       if(r.count!=count)return bad();
       for(UINT i=0;i<count;i++)if(r.args[i].param.kind!=params[i].kind||r.args[i].param.words!=params[i].words||r.args[i].param.heap!=params[i].heap||r.args[i].param.descriptors!=params[i].descriptors)return bad();
       return true;
    }
    r=Root{};unsigned counts[64]{};UINT cost=0;
    for(UINT i=0;i<count;i++){
       auto p=params[i];
       UINT add=0;
       switch(p.kind){
       case Kind::Constants:if(!p.words||p.words>64||p.descriptors)return bad();add=p.words;counts[i]=p.words;break;
       case Kind::Table:if(p.words||(p.heap!=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV&&p.heap!=D3D12_DESCRIPTOR_HEAP_TYPE_SAMPLER))return bad();add=1;break;
       case Kind::CBV:case Kind::SRV:case Kind::UAV:if(p.words||p.descriptors)return bad();add=2;break;
       default:return bad();
       }
       if(add>64-cost)return bad();cost+=add;r.args[i].param=p;
    }
    if(!r.constants.Begin(g,counts,count))return bad();
    r.sig=sig;r.count=count;r.set=true;return true;
 }
 bool Constants(UINT64 g,bool compute,UINT index,UINT offset,UINT count,const UINT* words)noexcept{
    if(!accept(g)||!root(compute).constants.Write(g,index,offset,count,words))return bad();return true;
 }
 bool Address(UINT64 g,bool compute,UINT index,Kind kind,UINT64 value)noexcept{
    if(!accept(g)||!value)return bad();auto& r=root(compute);
    if(!r.set||index>=r.count||r.args[index].param.kind!=kind||kind==Kind::Constants)return bad();
    if(kind==Kind::Table&&!inHeap(r.args[index].param.heap,value))return bad();
    if(kind==Kind::CBV&&value%256)return bad();
    if((kind==Kind::SRV||kind==Kind::UAV)&&value%4)return bad();
    r.args[index].value=value;r.args[index].known=true;return true;
 }
 // Only for actual owner-provided, complete layout/heap/VA lifetime evidence.
 // Requiring both roots (even empty signatures) intentionally limits admission.
 // Observed completeness is NOT ownership, lifetime or permission to replay.
 // Diagnostic mask for passive observer only. Does not confer ownership,
 // lifetime, or permission to replay. No addresses or parameter values.
 UINT DiagnosticMask(UINT64 g)const noexcept{
    if(g!=generation_||!g||!d_)return 0;
    return (valid_?1u:0u)|(heapsSet_?2u:0u)|(pso_?4u:0u)|
      (compute_.set?8u:0u)|(graphics_.set?16u:0u)|
      (complete(compute_)?32u:0u)|(complete(graphics_)?64u:0u);
 }
 bool BindingsKnown(UINT64 g)const noexcept{
    return valid_&&generation_==g&&heapsSet_&&pso_&&complete(compute_)&&complete(graphics_)&&SUCCEEDED(d_->GetDeviceRemovedReason());
 }
 bool Seal(UINT64 g,bool ownerLayoutAndLifetime)noexcept{
    if(!accept(g)||!ownerLayoutAndLifetime||!BindingsKnown(g))return false;
    sealed_=true;return true;
 }
 bool Ready(ID3D12GraphicsCommandList* l,UINT64 g)const noexcept{
    return valid_&&sealed_&&generation_==g&&Same(list_.Get(),l)&&SUCCEEDED(d_->GetDeviceRemovedReason());
 }
 bool Retain(std::vector<ComPtr<IUnknown>>& out)const{
    if(!valid_||!sealed_)return false;
    try{
       for(auto* p:{static_cast<IUnknown*>(pso_.Get()),static_cast<IUnknown*>(compute_.sig.Get()),static_cast<IUnknown*>(graphics_.sig.Get()),static_cast<IUnknown*>(heaps_[0].Get()),static_cast<IUnknown*>(heaps_[1].Get())})
          if(p){ComPtr<IUnknown> ref=p;out.push_back(ref);}
       return true;
    }catch(...){return false;}
 }
 // Stricter alpha-only admission. Every bound descriptor table must have
 // a matching exact range and explicit immutable owner manifest; every
 // non-table root GPU VA must fall within a retained same-device buffer.
 // The owner supplies actual descriptor identities and full access extents;
 // these checks cannot prove arbitrary third-party descriptor contents.
 bool VerifyAlphaLifetime(ID3D12GraphicsCommandList* l,UINT64 g,
      const std::vector<TableLifetime>& tables,const std::vector<BufferLifetime>& buffers,const std::vector<ComPtr<IUnknown>>& deps)const noexcept{
    if(!Ready(l,g)||tables.size()>64||buffers.size()>64||deps.empty()||deps.size()>24)return false;
    auto retained=[&](ID3D12Resource* r){
       if(!Device(d_.Get(),r))return false;
       for(const auto& dep:deps)if(Same(dep.Get(),r))return true;
       return false;
    };
    for(const auto& dep:deps)if(!dep)return false;
    for(const auto& t:tables){
       if(!t.heap||!t.base||!t.count||!t.immutableUntilRetire||!Device(d_.Get(),t.heap)||
          t.resources.size()>24)return false;
       auto desc=t.heap->GetDesc();
       if(desc.Type!=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV&&desc.Type!=D3D12_DESCRIPTOR_HEAP_TYPE_SAMPLER)return false;
       auto& h=heaps_[desc.Type==D3D12_DESCRIPTOR_HEAP_TYPE_SAMPLER?1:0];
       if(!Same(h.Get(),t.heap)||!inHeap(desc.Type,t.base))return false;
       UINT64 start=h->GetGPUDescriptorHandleForHeapStart().ptr;
       UINT stride=d_->GetDescriptorHandleIncrementSize(desc.Type);
       if(t.count>UINT64(desc.NumDescriptors)-(t.base-start)/stride)return false;
       // Null descriptors and sampler-only tables require an explicit
       // owner manifest; a resource table is conservatively nonempty.
       if(desc.Type==D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV&&t.resources.empty())return false;
       if(desc.Type==D3D12_DESCRIPTOR_HEAP_TYPE_SAMPLER&&!t.resources.empty())return false;
       for(const auto& r:t.resources)if(!retained(r.Get()))return false;
    }
    for(const auto& b:buffers){
       if(!b.address||!b.bytes||!b.retainedUntilRetire||!retained(b.resource.Get()))return false;
       auto desc=b.resource->GetDesc();UINT64 start=b.resource->GetGPUVirtualAddress();
       if(desc.Dimension!=D3D12_RESOURCE_DIMENSION_BUFFER||!start||b.address<start||
          b.address-start>=desc.Width||b.bytes>desc.Width-(b.address-start))return false;
    }
    for(const auto* root:{&compute_,&graphics_})for(UINT i=0;i<root->count;++i){
       const auto& b=root->args[i];
       if(b.param.kind==Kind::Constants)continue;
       if(b.param.kind==Kind::Table){
          if(!b.param.descriptors)return false;
          auto& heap=heaps_[b.param.heap==D3D12_DESCRIPTOR_HEAP_TYPE_SAMPLER?1:0];
          UINT matches=0;
          for(const auto& t:tables)if(Same(heap.Get(),t.heap)&&t.base==b.value&&t.count==b.param.descriptors)++matches;
          if(matches!=1)return false;
       }else{
          UINT matches=0;
          for(const auto& claim:buffers){
             if(claim.address!=b.value)continue;
             auto desc=claim.resource->GetDesc();
             if(b.param.kind==Kind::CBV&&claim.bytes<256)continue;
             if((b.param.kind==Kind::SRV||b.param.kind==Kind::UAV)&&claim.bytes<4)continue;
             if(b.param.kind==Kind::UAV&&!(desc.Flags&D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS))continue;
             ++matches;
          }
          if(matches!=1)return false;
       }
    }
    return true;
 }
 bool Replay(ID3D12GraphicsCommandList* l,UINT64 g)const noexcept{
    if(!Ready(l,g))return false;
    ID3D12DescriptorHeap* h[2]{};UINT count=0;for(auto& x:heaps_)if(x)h[count++]=x.Get();
    l->SetDescriptorHeaps(count,h);
    replayRoot(l,compute_,true);replayRoot(l,graphics_,false);l->SetPipelineState(pso_.Get());return true;
 }
};
}
