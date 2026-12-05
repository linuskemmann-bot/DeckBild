// Real D3D12 WARP object test of passive binding observations. No game proof.
#include "RealismBindingObserve.h"
#include <dxgi1_6.h>
#include <d3dcompiler.h>
#include <iostream>
#include <stdexcept>
using namespace RealismBindingObserve;
static void check(bool b,const char* why){if(!b)throw std::runtime_error(why);}
static void hr(HRESULT r){check(SUCCEEDED(r),"D3D12 call failed");}
int main(){try{
 ComPtr<IDXGIFactory4> factory;hr(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
 ComPtr<IDXGIAdapter> warp;hr(factory->EnumWarpAdapter(IID_PPV_ARGS(&warp)));
 ComPtr<ID3D12Device> d;hr(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&d)));
 ComPtr<ID3D12CommandAllocator> alloc;hr(d->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&alloc)));
 ComPtr<ID3D12GraphicsCommandList> l;hr(d->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,alloc.Get(),nullptr,IID_PPV_ARGS(&l)));
 D3D12_ROOT_PARAMETER1 param{};param.ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;
 param.Constants.Num32BitValues=2;param.ShaderVisibility=D3D12_SHADER_VISIBILITY_ALL;
 D3D12_VERSIONED_ROOT_SIGNATURE_DESC v{};v.Version=D3D_ROOT_SIGNATURE_VERSION_1_2;
 v.Desc_1_2.NumParameters=1;v.Desc_1_2.pParameters=&param;
 auto parsed=Parse(v);check(parsed.valid&&parsed.count==1&&parsed.params[0].words==2,"1.2 parse");
 auto unsupported=v;unsupported.Desc_1_2.Flags=D3D12_ROOT_SIGNATURE_FLAG_CBV_SRV_UAV_HEAP_DIRECTLY_INDEXED;
 check(!Parse(unsupported).valid,"unsupported direct heap indexing admitted");
 // Use a supported serialized root for actual D3D12 objects. The 1.2
 // parameter-layout test above is independent of WARP driver support.
 v.Version=D3D_ROOT_SIGNATURE_VERSION_1_1;v.Desc_1_1.NumParameters=1;v.Desc_1_1.pParameters=&param;
 ComPtr<ID3DBlob> blob,error;hr(D3D12SerializeVersionedRootSignature(&v,&blob,&error));
 ComPtr<ID3D12RootSignature> compute,unknown;
 hr(d->CreateRootSignature(0,blob->GetBufferPointer(),blob->GetBufferSize(),IID_PPV_ARGS(&compute)));
 // A distinct unknown root (two parameters are not required here).
 D3D12_ROOT_SIGNATURE_DESC empty{};blob.Reset();error.Reset();
 hr(D3D12SerializeRootSignature(&empty,D3D_ROOT_SIGNATURE_VERSION_1,&blob,&error));
 ComPtr<ID3D12RootSignature> graphics;
 hr(d->CreateRootSignature(0,blob->GetBufferPointer(),blob->GetBufferSize(),IID_PPV_ARGS(&graphics)));
 const char shader[]="cbuffer P:register(b0){uint x;uint y;} [numthreads(1,1,1)]void main(){}";
 ComPtr<ID3DBlob> cs;error.Reset();hr(D3DCompile(shader,sizeof(shader)-1,nullptr,nullptr,nullptr,"main","cs_5_0",0,0,&cs,&error));
 D3D12_COMPUTE_PIPELINE_STATE_DESC p{};p.pRootSignature=compute.Get();p.CS={cs->GetBufferPointer(),cs->GetBufferSize()};
 ComPtr<ID3D12PipelineState> pso;hr(d->CreateComputePipelineState(&p,IID_PPV_ARGS(&pso)));
 Journal j;D3D12_VERSIONED_ROOT_SIGNATURE_DESC g{};g.Version=D3D_ROOT_SIGNATURE_VERSION_1_0;
 j.Created(compute.Get(),Parse(v));
 hr(l->Close());hr(alloc->Reset());hr(l->Reset(alloc.Get(),pso.Get()));
 j.Reset(l.Get(),pso.Get(),S_OK,100);
 // Unknown graphics root must never count as a known state.
 l->SetGraphicsRootSignature(graphics.Get());j.Signature(l.Get(),false,graphics.Get(),101);
 auto bad=j.Inspect(l.Get(),101);
 check(bad.sampled&&!bad.complete&&bad.failure==BindingFailure::UnknownRoot&&bad.generation!=0,"unknown root not diagnosed");
 hr(l->Close());j.Close(l.Get());hr(alloc->Reset());hr(l->Reset(alloc.Get(),pso.Get()));
 j.Created(graphics.Get(),Parse(g));j.Reset(l.Get(),pso.Get(),S_OK,5200);
 l->SetDescriptorHeaps(0,nullptr);j.Heaps(l.Get(),0,nullptr,5201);
 l->SetComputeRootSignature(compute.Get());j.Signature(l.Get(),true,compute.Get(),5202);
 l->SetGraphicsRootSignature(graphics.Get());j.Signature(l.Get(),false,graphics.Get(),5203);
 UINT value=17;l->SetComputeRoot32BitConstant(0,value,0);j.Constants(l.Get(),true,0,0,1,&value,5204);
 auto partial=j.Inspect(l.Get(),5205);check(partial.sampled&&partial.observed&&!partial.complete&&partial.failure==BindingFailure::None&&partial.mask==95,"incomplete constants incorrectly accepted");
 value=23;l->SetComputeRoot32BitConstant(0,value,1);j.Constants(l.Get(),true,0,1,1,&value,10206);
 auto ok=j.Inspect(l.Get(),10206);check(ok.sampled&&ok.observed&&ok.complete&&ok.failure==BindingFailure::None&&ok.mask==127,"complete explicit binding observations denied");
 // No ownership or lifetime proof was created by this observation.
 hr(l->Close());j.Close(l.Get());
 auto gone=j.Inspect(l.Get(),15207);check(gone.sampled&&!gone.complete&&gone.failure==BindingFailure::MissingList,"closed list retained as ready");
 std::cout<<"PASS real D3D12 root layout 1.2 parsing, unknown layout denial, partial constants, complete passive bindings, close invalidation; no owner approval\n";
 return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
