// Real signatures, heaps and list on WARP. Journal receives the same
// observations as the instrumented host. It does not record GPU commands.
#include "RealismBindingObserve.h"
#include <dxgi1_6.h>
#include <iostream>
#include <stdexcept>
using namespace RealismBindingObserve;
void req(bool v){if(!v)throw std::runtime_error("binding observation assertion");}
int main(){try{
 ComPtr<IDXGIFactory4> f;req(SUCCEEDED(CreateDXGIFactory1(IID_PPV_ARGS(&f))));
 ComPtr<IDXGIAdapter> warp;req(SUCCEEDED(f->EnumWarpAdapter(IID_PPV_ARGS(&warp))));
 ComPtr<ID3D12Device> d;req(SUCCEEDED(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&d))));
 ComPtr<ID3D12CommandAllocator> al;req(SUCCEEDED(d->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&al))));
 ComPtr<ID3D12GraphicsCommandList> l;req(SUCCEEDED(d->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,al.Get(),nullptr,IID_PPV_ARGS(&l))));
 D3D12_DESCRIPTOR_RANGE range{};range.RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_UAV;range.NumDescriptors=1;
 D3D12_ROOT_PARAMETER p[2]{};p[0].ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;p[0].Constants.Num32BitValues=4;
 p[1].ParameterType=D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;p[1].DescriptorTable.NumDescriptorRanges=1;p[1].DescriptorTable.pDescriptorRanges=&range;
 D3D12_ROOT_SIGNATURE_DESC desc{};desc.NumParameters=2;desc.pParameters=p;
 ComPtr<ID3DBlob> blob,error;req(SUCCEEDED(D3D12SerializeRootSignature(&desc,D3D_ROOT_SIGNATURE_VERSION_1,&blob,&error)));
 ComPtr<ID3D12RootSignature> sig;req(SUCCEEDED(d->CreateRootSignature(0,blob->GetBufferPointer(),blob->GetBufferSize(),IID_PPV_ARGS(&sig))));
 ComPtr<ID3D12VersionedRootSignatureDeserializer> parser;req(SUCCEEDED(D3D12CreateVersionedRootSignatureDeserializer(blob->GetBufferPointer(),blob->GetBufferSize(),IID_PPV_ARGS(&parser))));
 auto layout=Parse(*parser->GetUnconvertedRootSignatureDesc());req(layout.valid&&layout.count==2&&layout.params[0].words==4&&layout.params[1].kind==K::Table);
 D3D12_VERSIONED_ROOT_SIGNATURE_DESC v{};v.Version=D3D_ROOT_SIGNATURE_VERSION_1_0;v.Desc_1_0=desc;
 v.Desc_1_0.Flags=static_cast<D3D12_ROOT_SIGNATURE_FLAGS>(0x400);req(!Parse(v).valid);v.Desc_1_0.Flags=D3D12_ROOT_SIGNATURE_FLAG_NONE;
 range.NumDescriptors=UINT_MAX;req(!Parse(v).valid);range.NumDescriptors=1;
 D3D12_DESCRIPTOR_HEAP_DESC hd{};hd.Type=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV;hd.NumDescriptors=2;hd.Flags=D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
 ComPtr<ID3D12DescriptorHeap> h,h2;req(SUCCEEDED(d->CreateDescriptorHeap(&hd,IID_PPV_ARGS(&h))));req(SUCCEEDED(d->CreateDescriptorHeap(&hd,IID_PPV_ARGS(&h2))));
 // No dispatch is required: observations cover actual binding API calls.
 Journal j;auto before=j.Inspect(l.Get(),1);req(before.sampled&&!before.observed&&!before.complete);
 j.Created(sig.Get(),layout);
 req(SUCCEEDED(l->Close()));auto hr=l->Reset(al.Get(),nullptr);req(SUCCEEDED(hr));j.Reset(l.Get(),nullptr,hr,5001);
 ID3D12DescriptorHeap* heaps[]={h.Get()};l->SetDescriptorHeaps(1,heaps);j.Heaps(l.Get(),1,heaps,5002);
 l->SetComputeRootSignature(sig.Get());j.Signature(l.Get(),true,sig.Get(),5003);
 l->SetGraphicsRootSignature(sig.Get());j.Signature(l.Get(),false,sig.Get(),5003);
 UINT a[]={1,2},b[]={3,4};l->SetComputeRoot32BitConstants(0,2,a,0);j.Constants(l.Get(),true,0,0,2,a,5004);
 l->SetComputeRoot32BitConstants(0,2,b,2);j.Constants(l.Get(),true,0,2,2,b,5005);
 l->SetComputeRootDescriptorTable(1,h->GetGPUDescriptorHandleForHeapStart());j.Address(l.Get(),true,1,K::Table,h->GetGPUDescriptorHandleForHeapStart().ptr,5006);
 auto partial=j.Inspect(l.Get(),5007);req(partial.sampled&&partial.observed&&!partial.complete&&partial.generation==1);
 j.Close(l.Get());req(SUCCEEDED(l->Close()));
 auto closed=j.Inspect(l.Get(),10008);req(closed.sampled&&!closed.observed);
 hr=l->Reset(al.Get(),nullptr);req(SUCCEEDED(hr));j.Reset(l.Get(),nullptr,hr,10009);
 j.Signature(l.Get(),true,nullptr,10010);
 auto invalid=j.Inspect(l.Get(),15009);req(invalid.sampled&&!invalid.observed&&!invalid.complete);
 j.Clear();req(SUCCEEDED(l->Close()));
 std::cout<<"PASS: actual serialized layout and root binding observations; unsupported layouts, incomplete state, closed generation and unknown signature denied\n";
 return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
