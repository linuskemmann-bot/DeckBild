// Actual WARP commands: restore compute and graphics bindings after clobber.
// Test-only runtime HLSL compiler; not part of DeckBild's shipped renderer.
#include "runway-host-restore.h"
#include <d3dcompiler.h>
#include <d3d12sdklayers.h>
#include <dxgi1_6.h>
#include <iostream>
#include <stdexcept>
#include <string>
#include <cstring>
using namespace realism::runway;
using K=HostRestore::Kind;
void req(bool ok){if(!ok)throw std::runtime_error("host restore assertion");}
void check(HRESULT hr){if(FAILED(hr))throw std::runtime_error("HRESULT "+std::to_string(unsigned(hr)));}
ComPtr<ID3DBlob> shader(const char* src,const char* entry,const char* profile){
 ComPtr<ID3DBlob> b,e;auto hr=D3DCompile(src,strlen(src),nullptr,nullptr,nullptr,entry,profile,D3DCOMPILE_ENABLE_STRICTNESS,0,&b,&e);
 if(FAILED(hr)&&e)std::cerr.write(static_cast<const char*>(e->GetBufferPointer()),e->GetBufferSize());check(hr);return b;
}
struct GPU{
 ComPtr<ID3D12Device> d;ComPtr<ID3D12CommandQueue> q;ComPtr<ID3D12CommandAllocator> al;
 ComPtr<ID3D12GraphicsCommandList> l;ComPtr<ID3D12Fence> f;
 GPU(){
  ComPtr<ID3D12Debug> debug;check(D3D12GetDebugInterface(IID_PPV_ARGS(&debug)));debug->EnableDebugLayer();
  ComPtr<IDXGIFactory4> factory;check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));ComPtr<IDXGIAdapter> warp;check(factory->EnumWarpAdapter(IID_PPV_ARGS(&warp)));
  check(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&d)));
  D3D12_COMMAND_QUEUE_DESC desc{};desc.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;check(d->CreateCommandQueue(&desc,IID_PPV_ARGS(&q)));
  check(d->CreateCommandAllocator(desc.Type,IID_PPV_ARGS(&al)));check(d->CreateCommandList(0,desc.Type,al.Get(),nullptr,IID_PPV_ARGS(&l)));
  check(d->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&f)));
 }
 ComPtr<ID3D12Resource> resource(D3D12_RESOURCE_DESC desc,D3D12_HEAP_TYPE type,D3D12_RESOURCE_STATES state){
  D3D12_HEAP_PROPERTIES h{};h.Type=type;h.CreationNodeMask=h.VisibleNodeMask=1;ComPtr<ID3D12Resource> r;check(d->CreateCommittedResource(&h,D3D12_HEAP_FLAG_NONE,&desc,state,nullptr,IID_PPV_ARGS(&r)));return r;
 }
 ComPtr<ID3D12Resource> buffer(UINT64 n,D3D12_HEAP_TYPE type,D3D12_RESOURCE_STATES state,D3D12_RESOURCE_FLAGS flags=D3D12_RESOURCE_FLAG_NONE){
  D3D12_RESOURCE_DESC b{};b.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;b.Width=n;b.Height=1;b.DepthOrArraySize=1;b.MipLevels=1;b.SampleDesc.Count=1;b.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;b.Flags=flags;return resource(b,type,state);
 }
 ComPtr<ID3D12DescriptorHeap> heap(D3D12_DESCRIPTOR_HEAP_TYPE type,bool visible){
  D3D12_DESCRIPTOR_HEAP_DESC desc{};desc.Type=type;desc.NumDescriptors=1;desc.Flags=visible?D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE:D3D12_DESCRIPTOR_HEAP_FLAG_NONE;
  ComPtr<ID3D12DescriptorHeap> h;check(d->CreateDescriptorHeap(&desc,IID_PPV_ARGS(&h)));return h;
 }
 ComPtr<ID3D12RootSignature> sig(const D3D12_ROOT_PARAMETER* p,UINT n){
  D3D12_ROOT_SIGNATURE_DESC desc{};desc.NumParameters=n;desc.pParameters=p;desc.Flags=D3D12_ROOT_SIGNATURE_FLAG_ALLOW_INPUT_ASSEMBLER_INPUT_LAYOUT;
  ComPtr<ID3DBlob> b,e;check(D3D12SerializeRootSignature(&desc,D3D_ROOT_SIGNATURE_VERSION_1,&b,&e));
  ComPtr<ID3D12RootSignature> s;check(d->CreateRootSignature(0,b->GetBufferPointer(),b->GetBufferSize(),IID_PPV_ARGS(&s)));return s;
 }
 void barrier(ID3D12Resource* r,D3D12_RESOURCE_STATES before,D3D12_RESOURCE_STATES after){
  D3D12_RESOURCE_BARRIER b{};b.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;b.Transition.pResource=r;b.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;b.Transition.StateBefore=before;b.Transition.StateAfter=after;l->ResourceBarrier(1,&b);
 }
 void upload(ID3D12Resource* r,UINT value){void* p=nullptr;D3D12_RANGE no{0,0};check(r->Map(0,&no,&p));memcpy(p,&value,4);r->Unmap(0,nullptr);}
 UINT read(ID3D12Resource* r){void* p=nullptr;D3D12_RANGE range{0,4};check(r->Map(0,&range,&p));UINT v;memcpy(&v,p,4);D3D12_RANGE no{0,0};r->Unmap(0,&no);return v;}
 void finish(){check(l->Close());ID3D12CommandList* batch[]={l.Get()};q->ExecuteCommandLists(1,batch);check(q->Signal(f.Get(),1));HANDLE e=CreateEventW(nullptr,FALSE,FALSE,nullptr);req(e!=nullptr);check(f->SetEventOnCompletion(1,e));DWORD wait=WaitForSingleObject(e,30000);CloseHandle(e);req(wait==WAIT_OBJECT_0);check(d->GetDeviceRemovedReason());
  ComPtr<ID3D12InfoQueue> info;check(d.As(&info));for(UINT64 i=0;i<info->GetNumStoredMessagesAllowedByRetrievalFilter();i++){SIZE_T n=0;check(info->GetMessage(i,nullptr,&n));std::vector<unsigned char> data(n);auto* m=reinterpret_cast<D3D12_MESSAGE*>(data.data());check(info->GetMessage(i,m,&n));if(m->Severity==D3D12_MESSAGE_SEVERITY_ERROR||m->Severity==D3D12_MESSAGE_SEVERITY_CORRUPTION)throw std::runtime_error(m->pDescription);}
 }
};
D3D12_ROOT_PARAMETER constants(UINT words){D3D12_ROOT_PARAMETER p{};p.ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;p.Constants.Num32BitValues=words;return p;}
D3D12_ROOT_PARAMETER address(D3D12_ROOT_PARAMETER_TYPE type,UINT reg){D3D12_ROOT_PARAMETER p{};p.ParameterType=type;p.Descriptor.ShaderRegister=reg;return p;}
int main(){try{
 GPU g;auto d=g.d.Get();auto l=g.l.Get();
 D3D12_DESCRIPTOR_RANGE range{};range.RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_UAV;range.NumDescriptors=1;
 D3D12_ROOT_PARAMETER table{};table.ParameterType=D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;table.DescriptorTable.NumDescriptorRanges=1;table.DescriptorTable.pDescriptorRanges=&range;
 D3D12_ROOT_PARAMETER cp[]={constants(4),table,address(D3D12_ROOT_PARAMETER_TYPE_CBV,1),address(D3D12_ROOT_PARAMETER_TYPE_SRV,0),address(D3D12_ROOT_PARAMETER_TYPE_UAV,1)};
 D3D12_ROOT_PARAMETER gp[]={constants(2),address(D3D12_ROOT_PARAMETER_TYPE_SRV,0)};
 auto csig=g.sig(cp,5),gsig=g.sig(gp,2),empty=g.sig(nullptr,0);
 auto cshader=shader("cbuffer C:register(b0){uint4 v;} cbuffer X:register(b1){uint x;} StructuredBuffer<uint> a:register(t0); RWStructuredBuffer<uint> o:register(u0); RWStructuredBuffer<uint> p:register(u1); [numthreads(1,1,1)] void main(){o[0]=v.x+v.y+v.z+v.w+x+a[0];p[0]=v.y*100+a[0];}","main","cs_5_1");
 D3D12_COMPUTE_PIPELINE_STATE_DESC cd{};cd.pRootSignature=csig.Get();cd.CS={cshader->GetBufferPointer(),cshader->GetBufferSize()};ComPtr<ID3D12PipelineState> cps;check(d->CreateComputePipelineState(&cd,IID_PPV_ARGS(&cps)));
 auto noop=shader("[numthreads(1,1,1)] void main(){}","main","cs_5_1");cd.pRootSignature=empty.Get();cd.CS={noop->GetBufferPointer(),noop->GetBufferSize()};ComPtr<ID3D12PipelineState> wrong;check(d->CreateComputePipelineState(&cd,IID_PPV_ARGS(&wrong)));
 const char* graphics="cbuffer C:register(b0){uint2 v;} StructuredBuffer<uint> a:register(t0); float4 vs(uint id:SV_VertexID):SV_Position {return float4(id==2?3:-1,id==1?-3:1,0,1);} uint ps():SV_Target {return v.x*10+v.y+a[0];}";
 auto vs=shader(graphics,"vs","vs_5_1"),ps=shader(graphics,"ps","ps_5_1");
 D3D12_GRAPHICS_PIPELINE_STATE_DESC gd{};gd.pRootSignature=gsig.Get();gd.VS={vs->GetBufferPointer(),vs->GetBufferSize()};gd.PS={ps->GetBufferPointer(),ps->GetBufferSize()};
 auto& blend=gd.BlendState.RenderTarget[0];blend.SrcBlend=D3D12_BLEND_ONE;blend.DestBlend=D3D12_BLEND_ZERO;blend.BlendOp=D3D12_BLEND_OP_ADD;blend.SrcBlendAlpha=D3D12_BLEND_ONE;blend.DestBlendAlpha=D3D12_BLEND_ZERO;blend.BlendOpAlpha=D3D12_BLEND_OP_ADD;blend.LogicOp=D3D12_LOGIC_OP_NOOP;blend.RenderTargetWriteMask=D3D12_COLOR_WRITE_ENABLE_ALL;
 gd.SampleMask=UINT_MAX;gd.RasterizerState.FillMode=D3D12_FILL_MODE_SOLID;gd.RasterizerState.CullMode=D3D12_CULL_MODE_NONE;gd.RasterizerState.DepthClipEnable=TRUE;
 gd.DepthStencilState.DepthWriteMask=D3D12_DEPTH_WRITE_MASK_ZERO;gd.DepthStencilState.DepthFunc=D3D12_COMPARISON_FUNC_ALWAYS;
 gd.DepthStencilState.FrontFace={D3D12_STENCIL_OP_KEEP,D3D12_STENCIL_OP_KEEP,D3D12_STENCIL_OP_KEEP,D3D12_COMPARISON_FUNC_ALWAYS};gd.DepthStencilState.BackFace=gd.DepthStencilState.FrontFace;
 gd.PrimitiveTopologyType=D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;gd.NumRenderTargets=1;gd.RTVFormats[0]=DXGI_FORMAT_R32_UINT;gd.SampleDesc.Count=1;
 ComPtr<ID3D12PipelineState> gps;check(d->CreateGraphicsPipelineState(&gd,IID_PPV_ARGS(&gps)));
 auto u=g.buffer(4,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS),u2=g.buffer(4,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
 auto cb=g.buffer(256,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ),srv=g.buffer(4,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);g.upload(cb.Get(),7);g.upload(srv.Get(),11);
 auto heap=g.heap(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV,true),other=g.heap(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV,true),sampler=g.heap(D3D12_DESCRIPTOR_HEAP_TYPE_SAMPLER,true);
 D3D12_UNORDERED_ACCESS_VIEW_DESC view{};view.ViewDimension=D3D12_UAV_DIMENSION_BUFFER;view.Buffer.NumElements=1;view.Buffer.StructureByteStride=4;
 d->CreateUnorderedAccessView(u.Get(),nullptr,&view,heap->GetCPUDescriptorHandleForHeapStart());
 d->CreateUnorderedAccessView(u2.Get(),nullptr,&view,other->GetCPUDescriptorHandleForHeapStart());
 D3D12_RESOURCE_DESC td{};td.Dimension=D3D12_RESOURCE_DIMENSION_TEXTURE2D;td.Width=td.Height=1;td.DepthOrArraySize=td.MipLevels=1;td.Format=DXGI_FORMAT_R32_UINT;td.SampleDesc.Count=1;td.Flags=D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET;
 auto target=g.resource(td,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_RENDER_TARGET);auto rtv=g.heap(D3D12_DESCRIPTOR_HEAP_TYPE_RTV,false);
 auto rtvHandle=rtv->GetCPUDescriptorHandleForHeapStart();d->CreateRenderTargetView(target.Get(),nullptr,rtvHandle);
 HostRestore::Param c[]={{K::Constants,4},{K::Table,0},{K::CBV,0},{K::SRV,0},{K::UAV,0}},p[]={{K::Constants,2},{K::SRV,0}};
 ID3D12DescriptorHeap* hs[]={heap.Get(),sampler.Get()},*clobber[]={other.Get()};
 UINT ca[]={2,3},tail[]={5,7},patch=13,ga[]={17,19};
 auto capture=[&](HostRestore& s,UINT64 gen,ID3D12PipelineState* state){
   req(s.Begin(d,l,gen));req(s.Pipeline(gen,state));req(s.Heaps(gen,2,hs));req(s.Signature(gen,true,csig.Get(),c,5));req(s.Signature(gen,false,gsig.Get(),p,2));
   req(s.Constants(gen,true,0,0,2,ca));req(!s.Seal(gen,true));req(s.Constants(gen,true,0,2,2,tail));req(s.Constants(gen,true,0,1,1,&patch));req(s.Constants(gen,false,0,0,2,ga));
   req(s.Address(gen,true,1,K::Table,heap->GetGPUDescriptorHandleForHeapStart().ptr));req(s.Address(gen,true,2,K::CBV,cb->GetGPUVirtualAddress()));req(s.Address(gen,true,3,K::SRV,srv->GetGPUVirtualAddress()));req(s.Address(gen,true,4,K::UAV,u2->GetGPUVirtualAddress()));req(s.Address(gen,false,1,K::SRV,srv->GetGPUVirtualAddress()));
 };
 HostRestore compute;capture(compute,1,cps.Get());
 req(!compute.Seal(1,false));req(compute.Seal(1,true));req(!compute.Replay(l,2));
 std::vector<ComPtr<IUnknown>> retained;req(compute.Retain(retained)&&retained.size()==5);
 auto dirty=[&](){l->SetDescriptorHeaps(1,clobber);l->SetComputeRootSignature(empty.Get());l->SetGraphicsRootSignature(empty.Get());l->SetPipelineState(wrong.Get());};
 dirty();req(compute.Replay(l,1));l->Dispatch(1,1,1);
 HostRestore graphic;capture(graphic,1,gps.Get());req(graphic.Seal(1,true));dirty();req(graphic.Replay(l,1));
 D3D12_VIEWPORT vp{0,0,1,1,0,1};D3D12_RECT rect{0,0,1,1};l->RSSetViewports(1,&vp);l->RSSetScissorRects(1,&rect);l->OMSetRenderTargets(1,&rtvHandle,FALSE,nullptr);l->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
 float black[4]{};l->ClearRenderTargetView(rtvHandle,black,0,nullptr);l->DrawInstanced(3,1,0,0);
 auto r0=g.buffer(4,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST),r1=g.buffer(4,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST),r2=g.buffer(256,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
 g.barrier(u.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);l->CopyResource(r0.Get(),u.Get());
 g.barrier(u2.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);l->CopyResource(r1.Get(),u2.Get());
 g.barrier(target.Get(),D3D12_RESOURCE_STATE_RENDER_TARGET,D3D12_RESOURCE_STATE_COPY_SOURCE);
 D3D12_TEXTURE_COPY_LOCATION src{};src.pResource=target.Get();src.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
 D3D12_TEXTURE_COPY_LOCATION dst{};dst.pResource=r2.Get();dst.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;dst.PlacedFootprint.Footprint={DXGI_FORMAT_R32_UINT,1,1,1,256};
 l->CopyTextureRegion(&dst,0,0,0,&src,nullptr);
 HostRestore changed;capture(changed,1,cps.Get());req(changed.Heaps(1,1,clobber));req(!changed.Seal(1,true));req(!changed.Replay(l,1));
 HostRestore stale;capture(stale,1,cps.Get());req(!stale.Constants(2,true,0,0,1,&patch));req(!stale.Seal(1,true));
 g.finish();
 UINT a=g.read(r0.Get()),b=g.read(r1.Get()),z=g.read(r2.Get());std::cout<<"restored_compute="<<a<<","<<b<<" restored_graphics="<<z<<"\n";
 req(a==45&&b==1311&&z==200);
 std::cout<<"PASS: actual compute and graphics outputs after full binding clobber/replay; incomplete, wrong-generation and heap-change snapshots denied; D3D12 debug layer clean\n";
 return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
