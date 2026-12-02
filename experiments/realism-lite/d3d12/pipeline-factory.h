#pragma once
#include "frame-runtime.h"
#include "embedded-kernel.h"
// Header is produced only by the separately pinned candidate build.
#if __has_include("embedded-axial-candidate.h") && !defined(REALISM_INCLUDE_AXIAL_CANDIDATE)
#define REALISM_INCLUDE_AXIAL_CANDIDATE 1
#endif
#ifdef REALISM_INCLUDE_AXIAL_CANDIDATE
#include "embedded-axial-candidate.h"
#endif
#ifdef REALISM_INCLUDE_HDR_FIXTURE
#include "embedded-hdr-fixture.h"
#endif
#if __has_include("embedded-hdr-direct.h") && !defined(REALISM_INCLUDE_HDR_DIRECT)
#define REALISM_INCLUDE_HDR_DIRECT 1
#endif
#ifdef REALISM_INCLUDE_HDR_DIRECT
#include "embedded-hdr-direct.h"
#endif
#if defined(REALISM_RGB_DETAIL_RESEARCH)
#include "embedded-rgb-detail.h"
#endif
#include "model-route.h"
namespace realism {
inline constexpr bool HasAxialModel() noexcept {
#ifdef REALISM_INCLUDE_AXIAL_CANDIDATE
    return true;
#else
    return false;
#endif
}
inline constexpr bool HasDirectHdrModel() noexcept {
#ifdef REALISM_INCLUDE_HDR_DIRECT
    return true;
#else
    return false;
#endif
}
// Host-owned immutable pipelines, no game resources, queue or dispatch.
inline Pipelines CreatePipelineRoot(ID3D12Device* device){
    if(!device)throw std::invalid_argument("missing device");
    D3D12_FEATURE_DATA_FORMAT_SUPPORT support{DXGI_FORMAT_R16G16B16A16_FLOAT};
    Check(device->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT,&support,sizeof(support)));
    if(!(support.Support1&D3D12_FORMAT_SUPPORT1_TEXTURE2D)||
       !(support.Support1&D3D12_FORMAT_SUPPORT1_SHADER_LOAD)||
       !(support.Support2&D3D12_FORMAT_SUPPORT2_UAV_TYPED_STORE))
       throw std::runtime_error("FP16 texture support missing");
    Pipelines p;
    D3D12_DESCRIPTOR_RANGE ranges[2]{};
    ranges[0].RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_SRV;ranges[0].NumDescriptors=4;
    ranges[1].RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_UAV;ranges[1].NumDescriptors=1;
    D3D12_ROOT_PARAMETER params[3]{};
    for(int i=0;i<2;i++){
      params[i].ParameterType=D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;
      params[i].DescriptorTable.NumDescriptorRanges=1;params[i].DescriptorTable.pDescriptorRanges=&ranges[i];
      params[i].ShaderVisibility=D3D12_SHADER_VISIBILITY_ALL;
    }
    params[2].ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;
    params[2].Constants.Num32BitValues=8;params[2].ShaderVisibility=D3D12_SHADER_VISIBILITY_ALL;
    D3D12_ROOT_SIGNATURE_DESC rd{};rd.NumParameters=3;rd.pParameters=params;
    ComPtr<ID3DBlob> sig,err;
    Check(D3D12SerializeRootSignature(&rd,D3D_ROOT_SIGNATURE_VERSION_1,&sig,&err));
    Check(device->CreateRootSignature(0,sig->GetBufferPointer(),sig->GetBufferSize(),IID_PPV_ARGS(&p.root)));
    return p;
}
// Minimal presentation-only pipelines: allocate exactly the selected encoding.
// Preserve bytecode, weights and root layout. No unused baseline/HDR PSOs.
inline void SetPresentationWeights(Pipelines& p,ID3D12Device* device,const unsigned char* bytes,size_t size){
    D3D12_HEAP_PROPERTIES heap{};heap.Type=D3D12_HEAP_TYPE_UPLOAD;heap.CreationNodeMask=heap.VisibleNodeMask=1;
    D3D12_RESOURCE_DESC d{};d.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;d.Width=size;
    d.Height=1;d.DepthOrArraySize=1;d.MipLevels=1;d.SampleDesc.Count=1;d.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
    Check(device->CreateCommittedResource(&heap,D3D12_HEAP_FLAG_NONE,&d,D3D12_RESOURCE_STATE_GENERIC_READ,nullptr,IID_PPV_ARGS(&p.weights)));
    void* ptr=nullptr;D3D12_RANGE read{0,0};Check(p.weights->Map(0,&read,&ptr));
    std::memcpy(ptr,bytes,size);p.weights->Unmap(0,nullptr);
}
inline ComPtr<ID3D12PipelineState> MakePresentationPSO(ID3D12Device* device,const Pipelines& p,const unsigned char* bytes,size_t size){
    D3D12_COMPUTE_PIPELINE_STATE_DESC d{};d.pRootSignature=p.root.Get();d.CS={bytes,size};
    ComPtr<ID3D12PipelineState> result;
    Check(device->CreateComputePipelineState(&d,IID_PPV_ARGS(&result)));return result;
}
inline Pipelines CreateEmbeddedPipelines(ID3D12Device* device){
    auto p=CreatePipelineRoot(device);
    auto make=[&](const unsigned char* bytes,size_t size){
      D3D12_COMPUTE_PIPELINE_STATE_DESC d{};d.pRootSignature=p.root.Get();d.CS={bytes,size};
      ComPtr<ID3D12PipelineState> result;
      Check(device->CreateComputePipelineState(&d,IID_PPV_ARGS(&result)));return result;
    };
    p.area=make(embedded::area,sizeof(embedded::area));p.infer=make(embedded::infer,sizeof(embedded::infer));
    p.composite=make(embedded::composite,sizeof(embedded::composite));
    p.hdrArea=make(embedded::hdr_area,sizeof(embedded::hdr_area));
    p.hdrComposite=make(embedded::hdr_composite,sizeof(embedded::hdr_composite));
    p.presentationPreview=make(embedded::presentation_preview,sizeof(embedded::presentation_preview));
    p.scrgbPresentation=make(embedded::scrgb_presentation,sizeof(embedded::scrgb_presentation));
    p.pqArea=make(embedded::pq_model_area,sizeof(embedded::pq_model_area));
    p.pqPresentation=make(embedded::pq_model_presentation,sizeof(embedded::pq_model_presentation));
    static_assert(sizeof(embedded::model)==1500);
    D3D12_HEAP_PROPERTIES heap{};heap.Type=D3D12_HEAP_TYPE_UPLOAD;heap.CreationNodeMask=heap.VisibleNodeMask=1;
    D3D12_RESOURCE_DESC d{};d.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;d.Width=sizeof(embedded::model);
    d.Height=1;d.DepthOrArraySize=1;d.MipLevels=1;d.SampleDesc.Count=1;d.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
    Check(device->CreateCommittedResource(&heap,D3D12_HEAP_FLAG_NONE,&d,D3D12_RESOURCE_STATE_GENERIC_READ,
      nullptr,IID_PPV_ARGS(&p.weights)));
    void* ptr=nullptr;D3D12_RANGE read{0,0};Check(p.weights->Map(0,&read,&ptr));
    std::memcpy(ptr,embedded::model,sizeof(embedded::model));p.weights->Unmap(0,nullptr);
    return p;
}
#ifdef REALISM_INCLUDE_AXIAL_CANDIDATE
// Explicit isolated SDR presentation only. Never used by FrameSlot.
inline Pipelines CreateAxialPresentationPipelines(ID3D12Device* device){
    auto p=CreatePipelineRoot(device);
    p.area=MakePresentationPSO(device,p,embedded::area,sizeof(embedded::area));
    p.infer=MakePresentationPSO(device,p,axial_candidate::axial_infer,sizeof(axial_candidate::axial_infer));
    p.presentationPreview=MakePresentationPSO(device,p,axial_candidate::axial_presentation,sizeof(axial_candidate::axial_presentation));
    static_assert(sizeof(axial_candidate::weights)==1500);
    SetPresentationWeights(p,device,axial_candidate::weights,sizeof(axial_candidate::weights));
    return p;
}
#endif
#if defined(REALISM_RGB_DETAIL_RESEARCH)
// Separate explicit CI build only. Do not select in ordinary release builds.
inline Pipelines CreateRgbDetailPresentationPipelines(ID3D12Device* device){
    // RGB SDR presentation needs exactly these three PSOs, not the full
    // baseline/axial/HDR bundle. No transient baseline model allocation.
    auto p=CreatePipelineRoot(device);
    auto make=[&](const unsigned char* bytes,size_t size){
        D3D12_COMPUTE_PIPELINE_STATE_DESC d{};d.pRootSignature=p.root.Get();d.CS={bytes,size};
        ComPtr<ID3D12PipelineState> result;
        Check(device->CreateComputePipelineState(&d,IID_PPV_ARGS(&result)));return result;
    };
    p.area=make(embedded::area,sizeof(embedded::area));
    p.infer=make(rgb_detail::infer,sizeof(rgb_detail::infer));
    p.presentationPreview=make(rgb_detail::composite,sizeof(rgb_detail::composite));
    static_assert(sizeof(rgb_detail::weights)==1552);
    D3D12_HEAP_PROPERTIES heap{};heap.Type=D3D12_HEAP_TYPE_UPLOAD;heap.CreationNodeMask=heap.VisibleNodeMask=1;
    D3D12_RESOURCE_DESC d{};d.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;d.Width=sizeof(rgb_detail::weights);
    d.Height=1;d.DepthOrArraySize=1;d.MipLevels=1;d.SampleDesc.Count=1;d.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
    Check(device->CreateCommittedResource(&heap,D3D12_HEAP_FLAG_NONE,&d,D3D12_RESOURCE_STATE_GENERIC_READ,nullptr,IID_PPV_ARGS(&p.weights)));
    void* ptr=nullptr;D3D12_RANGE read{0,0};Check(p.weights->Map(0,&read,&ptr));
    std::memcpy(ptr,rgb_detail::weights,sizeof(rgb_detail::weights));p.weights->Unmap(0,nullptr);
    return p;
}
#endif
#ifdef REALISM_INCLUDE_HDR_FIXTURE
// Test-only, never auto-selected by the host or ordinary build.
inline Pipelines CreateHdrFixturePipelines(ID3D12Device* device){
    auto p=CreateEmbeddedPipelines(device);
    auto make=[&](const unsigned char* bytes,size_t size){
        D3D12_COMPUTE_PIPELINE_STATE_DESC d{};d.pRootSignature=p.root.Get();d.CS={bytes,size};
        ComPtr<ID3D12PipelineState> result;
        Check(device->CreateComputePipelineState(&d,IID_PPV_ARGS(&result)));return result;
    };
    p.scrgbPresentation=make(hdr_fixture::hdr_fixture_scrgb,sizeof(hdr_fixture::hdr_fixture_scrgb));
    p.pqPresentation=make(hdr_fixture::hdr_fixture_pq,sizeof(hdr_fixture::hdr_fixture_pq));
    static_assert(sizeof(hdr_fixture::weights)==1500);
    void* ptr=nullptr;D3D12_RANGE read{0,0};Check(p.weights->Map(0,&read,&ptr));
    std::memcpy(ptr,hdr_fixture::weights,sizeof(hdr_fixture::weights));p.weights->Unmap(0,nullptr);
    return p;
}
#endif
#ifdef REALISM_INCLUDE_HDR_DIRECT
inline Pipelines CreateHdrDirectPipelines(ID3D12Device* device,bool pq){
    auto p=CreatePipelineRoot(device);
    p.infer=MakePresentationPSO(device,p,hdr_direct::hdr_direct_infer,sizeof(hdr_direct::hdr_direct_infer));
    if(pq){
        p.pqArea=MakePresentationPSO(device,p,embedded::pq_model_area,sizeof(embedded::pq_model_area));
        p.pqPresentation=MakePresentationPSO(device,p,hdr_direct::hdr_direct_pq,sizeof(hdr_direct::hdr_direct_pq));
    }else{
        p.hdrArea=MakePresentationPSO(device,p,embedded::hdr_area,sizeof(embedded::hdr_area));
        p.scrgbPresentation=MakePresentationPSO(device,p,hdr_direct::hdr_direct_scrgb,sizeof(hdr_direct::hdr_direct_scrgb));
    }
    static_assert(sizeof(hdr_direct::weights)==1500);
    SetPresentationWeights(p,device,hdr_direct::weights,sizeof(hdr_direct::weights));
    return p;
}
#endif
}
