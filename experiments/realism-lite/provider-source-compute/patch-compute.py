"""Add an actual SDK-owned compute identity pass to the proven 3.1.4 source route.
Fixture only. Reuses copy admission and resource lifecycle; no runtime activation."""
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
SDK="c6efa6bf7f2027b3ec94f28578bb5965eabb9e55"
def require(ok,why):
    if not ok:raise ValueError(why)
def replace(s,a,b):
    require(s.count(a)==1,"source anchor "+a[:80])
    return s.replace(a,b)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def main(root,receipt):
    copy_script=Path(__file__).resolve().parents[1]/"provider-source-copy/patch-source.py"
    spec=importlib.util.spec_from_file_location("copy_source",copy_script)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    mod.main(root,receipt)
    p=root/mod.SOURCE
    b=root/"sdk/src/backends/dx12/ffx_dx12.cpp"
    priv=root/"sdk/src/components/fsr3upscaler/ffx_fsr3upscaler_private.h"
    old=priv.read_bytes()
    blob=subprocess.check_output(["git","-C",str(root),"show",SDK+":sdk/src/components/fsr3upscaler/ffx_fsr3upscaler_private.h"])
    require(old.replace(b"\r\n",b"\n")==blob.replace(b"\r\n",b"\n"),"private header drift")
    q=old.decode("utf-8-sig").replace("\r\n","\n")
    q=replace(q,"    FfxPipelineState                    pipelinePrepareInputs;",
        "    FfxPipelineState                    deckbildIdentityPipeline;\n    FfxPipelineState                    pipelinePrepareInputs;")
    priv.write_text(q,encoding="utf-8",newline="\n")
    s=p.read_text()
    s=replace(s,"FFX_RESOURCE_FLAGS_NONE,FFX_RESOURCE_USAGE_READ_ONLY};\n        const FfxCreateResourceDescription create=",
              "FFX_RESOURCE_FLAGS_NONE,FFX_RESOURCE_USAGE_UAV};\n        const FfxCreateResourceDescription create=")
    s=replace(s,"        if(result!=FFX_OK)return result;\n    }\n    // copy resources",'''        if(result!=FFX_OK)return result;
        FfxPipelineDescription dbDesc{};
        dbDesc.stage=FFX_BIND_COMPUTE_SHADER_STAGE;
        const auto dbStatus=context->contextDescription.backendInterface.fpCreatePipeline(
            &context->contextDescription.backendInterface,FFX_EFFECT_FSR3UPSCALER,
            static_cast<FfxPass>(0x44424944u),0,&dbDesc,context->effectContextId,
            &context->deckbildIdentityPipeline);
        if(dbStatus!=FFX_OK)return dbStatus;
    }
    // copy resources''')
    s=replace(s,"    ffxSafeReleasePipeline(&context->contextDescription.backendInterface, &context->pipelinePrepareInputs, context->effectContextId);",
        "    ffxSafeReleasePipeline(&context->contextDescription.backendInterface, &context->deckbildIdentityPipeline, context->effectContextId);\n    ffxSafeReleasePipeline(&context->contextDescription.backendInterface, &context->pipelinePrepareInputs, context->effectContextId);")
    s=replace(s,"const bool dbEligible=dbPrivate.internalIndex>0",
        "const bool dbEligible=context->deckbildIdentityPipeline.pipeline && context->deckbildIdentityPipeline.rootSignature && dbPrivate.internalIndex>0")
    s=replace(s,'''        FfxGpuJobDescription job={FFX_GPU_JOB_COPY};
        wcscpy_s(job.jobLabel,L"DeckBild_RESEARCH_identity_copy");
        job.copyJobDescriptor.src=dbOriginal;
        job.copyJobDescriptor.dst=dbPrivate;''','''        // Old ABI copies FfxPipelineState by value. Constants are immutable
        // process-lifetime data; backend copies to its own CBV ring.
        static uint32_t dbConstants[4]={64,64,0x44424944u,0};
        FfxGpuJobDescription job={FFX_GPU_JOB_COMPUTE};
        wcscpy_s(job.jobLabel,L"DeckBild_RESEARCH_identity_compute");
        job.computeJobDescriptor.pipeline=context->deckbildIdentityPipeline;
        job.computeJobDescriptor.dimensions[0]=8;
        job.computeJobDescriptor.dimensions[1]=8;
        job.computeJobDescriptor.dimensions[2]=1;
        job.computeJobDescriptor.srvTextures[0].resource=dbOriginal;
        job.computeJobDescriptor.uavTextures[0].resource=dbPrivate;
        job.computeJobDescriptor.uavTextures[0].mip=0;
        job.computeJobDescriptor.cbs[0].num32BitEntries=4;
        job.computeJobDescriptor.cbs[0].data=dbConstants;''')
    s=s.replace("DECKBILD_RESEARCH_COPY_","DECKBILD_RESEARCH_COMPUTE_")
    p.write_text(s,encoding="utf-8",newline="\n")
    t=b.read_text()
    # Do not change any original FSR pipeline generation; a distinct
    # research-only pass uses backend-owned root signature and PSO.
    root_shader=r'''
// DeckBild isolated research pass. Not part of AMD's shader set.
static FfxErrorCode DeckBildIdentityCreate(ID3D12Device* device,FfxPipelineState* out)
{
    if(!device||!out)return FFX_ERROR_BACKEND_API_ERROR;
    *out={};
    const char shader[]=R"DB(
Texture2D<float4> InputColor : register(t0);
RWTexture2D<float4> OutputColor : register(u0);
cbuffer Dimensions : register(b0) { uint Width; uint Height; uint Cookie; uint Reserved; };
[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID) {
    if(id.x<Width && id.y<Height && Cookie==0x44424944u)
        OutputColor[id.xy]=InputColor.Load(int3(id.xy,0));
}
)DB";
    ID3DBlob* code=nullptr;ID3DBlob* errors=nullptr;
    HRESULT hr=D3DCompile(shader,sizeof(shader)-1,"DeckBild_identity",nullptr,nullptr,"main","cs_5_1",
        D3DCOMPILE_ENABLE_STRICTNESS|D3DCOMPILE_IEEE_STRICTNESS|D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&code,&errors);
    if(errors){std::fprintf(stderr,"%s",static_cast<const char*>(errors->GetBufferPointer()));errors->Release();}
    if(FAILED(hr)||!code){if(code)code->Release();return FFX_ERROR_BACKEND_API_ERROR;}
    D3D12_DESCRIPTOR_RANGE ranges[2]{};
    ranges[0].RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_UAV;ranges[0].NumDescriptors=1;
    ranges[1].RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_SRV;ranges[1].NumDescriptors=1;
    D3D12_ROOT_PARAMETER params[3]{};
    for(unsigned i=0;i<2;++i){
        params[i].ParameterType=D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;
        params[i].DescriptorTable.NumDescriptorRanges=1;
        params[i].DescriptorTable.pDescriptorRanges=&ranges[i];
        params[i].ShaderVisibility=D3D12_SHADER_VISIBILITY_ALL;
    }
    params[2].ParameterType=D3D12_ROOT_PARAMETER_TYPE_CBV;
    params[2].Descriptor.ShaderRegister=0;
    params[2].ShaderVisibility=D3D12_SHADER_VISIBILITY_ALL;
    D3D12_ROOT_SIGNATURE_DESC rd{};rd.NumParameters=3;rd.pParameters=params;
    ID3DBlob* sig=nullptr;errors=nullptr;
    hr=D3D12SerializeRootSignature(&rd,D3D_ROOT_SIGNATURE_VERSION_1,&sig,&errors);
    if(errors)errors->Release();
    if(FAILED(hr)||!sig){if(sig)sig->Release();code->Release();return FFX_ERROR_BACKEND_API_ERROR;}
    ID3D12RootSignature* root=nullptr;
    hr=device->CreateRootSignature(0,sig->GetBufferPointer(),sig->GetBufferSize(),IID_PPV_ARGS(&root));sig->Release();
    if(FAILED(hr)||!root){if(root)root->Release();code->Release();return FFX_ERROR_BACKEND_API_ERROR;}
    D3D12_COMPUTE_PIPELINE_STATE_DESC ps{};ps.pRootSignature=root;ps.CS={code->GetBufferPointer(),code->GetBufferSize()};
    ID3D12PipelineState* pso=nullptr;
    hr=device->CreateComputePipelineState(&ps,IID_PPV_ARGS(&pso));code->Release();
    if(FAILED(hr)||!pso){if(pso)pso->Release();root->Release();return FFX_ERROR_BACKEND_API_ERROR;}
    out->rootSignature=root;out->pipeline=pso;out->passId=0x44424944u;
    out->srvTextureCount=1;out->uavTextureCount=1;out->constCount=1;
    out->srvTextureBindings[0].resourceIdentifier=2;out->uavTextureBindings[0].resourceIdentifier=59;
    wcscpy_s(out->name,L"DeckBild_RESEARCH_identity_compute");
    return FFX_OK;
}

'''
    t=replace(t,"FfxErrorCode CreatePipelineDX12(\n",root_shader+"FfxErrorCode CreatePipelineDX12(\n")
    t=replace(t,"    FfxShaderBlob shaderBlob = { };\n    backendInterface->fpGetPermutationBlobByIndex",
        '''    if(effect==FFX_EFFECT_FSR3UPSCALER && static_cast<uint32_t>(pass)==0x44424944u)
        return DeckBildIdentityCreate(dx12Device,outPipeline);
    FfxShaderBlob shaderBlob = { };
    backendInterface->fpGetPermutationBlobByIndex''')
    t=replace(t,'''                if(wcscmp(GpuJob->jobLabel,L"DeckBild_RESEARCH_identity_copy")==0 &&
                   errorCode==FFX_OK)
                    std::fprintf(stderr,"DECKBILD_RESEARCH_COPY_RECORDED\\n");''',"")
    t=replace(t,"                errorCode = executeGpuJobCompute(backendContext, GpuJob, dx12CommandList, effectContextId);",
        '''                errorCode = executeGpuJobCompute(backendContext, GpuJob, dx12CommandList, effectContextId);
                if(wcscmp(GpuJob->jobLabel,L"DeckBild_RESEARCH_identity_compute")==0 &&
                   GpuJob->computeJobDescriptor.pipeline.passId==0x44424944u && errorCode==FFX_OK)
                    std::fprintf(stderr,"DECKBILD_RESEARCH_COMPUTE_RECORDED\\n");''')
    b.write_text("#include <d3dcompiler.h>\n#pragma comment(lib,\"d3dcompiler.lib\")\n"+t,encoding="utf-8",newline="\n")
    r=json.loads(receipt.read_bytes())
    r.update(schema="deckbild-source-compute-patch-v1",patched_effect_sha256=sha(p),
             patched_backend_sha256=sha(b),original_private_header_sha256=hashlib.sha256(blob).hexdigest(),
             patched_private_header_sha256=sha(priv),compute_shader_model="cs_5_1",cbv_constants=4,
             runtime_approved=False)
    receipt.write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
if __name__=="__main__":main(Path(sys.argv[1]),Path(sys.argv[2]))
