"""Fixed-shape reset-only V11 research integration. Original shader math unchanged."""
import hashlib,importlib.util,json,re,sys
from pathlib import Path
def require(ok,why):
    if not ok:raise ValueError(why)
def once(s,a,b):
    require(s.count(a)==1,"anchor "+a[:80]);return s.replace(a,b)
def sha(b):return hashlib.sha256(b).hexdigest()
OWNER_PATCH=[
  [
    "#include <stdlib.h>",
    "#include <stdlib.h>\n#include <cstdio>\n#include \"@OWNER_HEADER@\""
  ],
  [
    "    uint32_t                debugLevel;",
    "    uint32_t                debugLevel;\n    deckbild::provider314::OwnerGate ownerGate{};"
  ],
  [
    "ffxReturnCode_t ffxProvider_FSR3Upscale::CreateContext(",
    "// Research-only serial owner binding. This is not a public SDK extension.\nusing namespace deckbild::provider314;\nstatic bool DeckBildSameDevice(ID3D12DeviceChild* child,ID3D12Device* expected){\n    ID3D12Device* device=nullptr;\n    if(!child||FAILED(child->GetDevice(IID_PPV_ARGS(&device)))||!device)return false;\n    bool same=device==expected;device->Release();return same;\n}\nstatic uint64_t DeckBildCompleted(const OwnerGate& gate){\n    return gate.lease.fence?static_cast<ID3D12Fence*>(gate.lease.fence)->GetCompletedValue():0;\n}\nstatic bool DeckBildConfigureOwner(InternalFsr3UpscalerUContext* ctx,const ffxConfigureDescUpscaleKeyValue* desc){\n    if(desc->header.pNext||!desc->ptr)return false;\n    const auto& x=*static_cast<const OwnerLease*>(desc->ptr);\n    auto& gate=ctx->ownerGate;\n    if(x.bytes!=sizeof(OwnerLease)||x.version!=1||!x.fence||!x.queue||!x.list)return false;\n    if(desc->u64==OwnerDiscard)return gate.Discard(x,DeckBildCompleted(gate));\n    if(desc->u64!=OwnerArm)return false;\n    auto* f=static_cast<ID3D12Fence*>(x.fence);\n    auto* q=static_cast<ID3D12CommandQueue*>(x.queue);\n    auto* l=static_cast<ID3D12GraphicsCommandList*>(x.list);\n    auto* device=reinterpret_cast<ID3D12Device*>(ctx->backendInterface.device);\n    if(!device||!DeckBildSameDevice(f,device)||!DeckBildSameDevice(q,device)||\n       !DeckBildSameDevice(l,device)||q->GetDesc().Type!=D3D12_COMMAND_LIST_TYPE_DIRECT||\n       l->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT)return false;\n    const bool fresh=gate.phase==OwnerPhase::Empty;\n    if(!gate.Arm(x,f->GetCompletedValue()))return false;\n    if(fresh){f->AddRef();q->AddRef();l->AddRef();}\n    return true;\n}\nstatic void DeckBildReleaseOwner(OwnerGate& gate){\n    if(gate.lease.list)static_cast<ID3D12GraphicsCommandList*>(gate.lease.list)->Release();\n    if(gate.lease.queue)static_cast<ID3D12CommandQueue*>(gate.lease.queue)->Release();\n    if(gate.lease.fence)static_cast<ID3D12Fence*>(gate.lease.fence)->Release();\n    gate={};\n}\n\nffxReturnCode_t ffxProvider_FSR3Upscale::CreateContext("
  ],
  [
    "        internal_context->header.provider = this;",
    "        internal_context->header.provider = this;\n        internal_context->ownerGate={};"
  ],
  [
    "    for (FfxUInt32 i = 0; i < FFX_FSR3_RESOURCE_IDENTIFIER_COUNT; i++)",
    "    if(!internal_context->ownerGate.CanDestroy(DeckBildCompleted(internal_context->ownerGate)))\n        return FFX_API_RETURN_ERROR_RUNTIME_ERROR;\n    for (FfxUInt32 i = 0; i < FFX_FSR3_RESOURCE_IDENTIFIER_COUNT; i++)"
  ],
  [
    "    alloc.dealloc(internal_context->backendInterface.scratchBuffer);",
    "    DeckBildReleaseOwner(internal_context->ownerGate);\n    alloc.dealloc(internal_context->backendInterface.scratchBuffer);"
  ],
  [
    "        TRY2(ffxFsr3UpscalerSetConstant(&internal_context->context, static_cast<FfxFsr3UpscalerConfigureKey>(desc->key), desc->ptr));",
    "        if(desc->key==OwnerKey)return DeckBildConfigureOwner(internal_context,desc)?FFX_API_RETURN_OK:FFX_API_RETURN_ERROR_RUNTIME_ERROR;\n        TRY2(ffxFsr3UpscalerSetConstant(&internal_context->context, static_cast<FfxFsr3UpscalerConfigureKey>(desc->key), desc->ptr));"
  ],
  [
    "        FfxFsr3UpscalerDispatchDescription dispatchParameters = {};",
    "        auto& gate=internal_context->ownerGate;\n        if(gate.phase==OwnerPhase::Faulted){\n            std::fprintf(stderr,\"DB_V11_CONTEXT_FAULT_LATCHED\\n\");\n            return FFX_API_RETURN_ERROR_RUNTIME_ERROR;\n        }\n        if(!gate.CanRecord(desc->commandList,DeckBildCompleted(gate)))\n            return FFX_API_RETURN_ERROR_RUNTIME_ERROR;\n        FfxFsr3UpscalerDispatchDescription dispatchParameters = {};"
  ],
  [
    "        TRY2(ffxFsr3UpscalerContextDispatch(&internal_context->context, &dispatchParameters));",
    "        const auto dbResult=ffxFsr3UpscalerContextDispatch(&internal_context->context,&dispatchParameters);\n        gate.Finish(dbResult==FFX_OK);\n        if(dbResult!=FFX_OK)return FFX_API_RETURN_ERROR_RUNTIME_ERROR;"
  ],
  [
    "    case FFX_API_DISPATCH_DESC_TYPE_UPSCALE_GENERATEREACTIVEMASK:\n    {\n        auto desc = reinterpret_cast<const ffxDispatchDescUpscaleGenerateReactiveMask*>(header);\n\n        FfxFsr3UpscalerGenerateReactiveDescription dispatchParameters = {};\n        dispatchParameters.commandList       = desc->commandList;\n        dispatchParameters.colorOpaqueOnly   = Convert(desc->colorOpaqueOnly);\n        dispatchParameters.colorPreUpscale   = Convert(desc->colorPreUpscale);\n        dispatchParameters.outReactive       = Convert(desc->outReactive);\n        dispatchParameters.renderSize.width  = desc->renderSize.width;\n        dispatchParameters.renderSize.height = desc->renderSize.height;\n        dispatchParameters.scale             = desc->scale;\n        dispatchParameters.cutoffThreshold   = desc->cutoffThreshold;\n        dispatchParameters.binaryValue       = desc->binaryValue;\n        dispatchParameters.flags             = desc->flags;\n\n        TRY2(ffxFsr3UpscalerContextGenerateReactiveMask(&internal_context->context, &dispatchParameters));\n        break;\n    }",
    "    case FFX_API_DISPATCH_DESC_TYPE_UPSCALE_GENERATEREACTIVEMASK:\n        return FFX_API_RETURN_ERROR_RUNTIME_ERROR; // no untracked research dispatch"
  ]
]
def main(root,weights,receipt):
    here=Path(__file__).resolve().parent
    modpath=here.parent/"provider-source-compute/patch-compute.py"
    spec=importlib.util.spec_from_file_location("compute_source",modpath)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    mod.main(root,receipt)
    p=root/"sdk/src/components/fsr3upscaler/ffx_fsr3upscaler.cpp"
    priv=p.with_name("ffx_fsr3upscaler_private.h")
    b=root/"sdk/src/backends/dx12/ffx_dx12.cpp"
    h=(root/"sdk/include/FidelityFX/gpu/fsr3upscaler/ffx_fsr3upscaler_resources.h").read_text()
    ids=set(re.findall(r"^#define\s+FFX_FSR3UPSCALER_RESOURCE_IDENTIFIER_\w+\s+(\d+)\b",h,re.M))
    require(not ids.intersection(str(i) for i in range(50,56)),"private slots occupied")
    # Include existing tested job assembly as exact bytes via absolute include.
    batch=here.parent/"provider-model/provider-v11-batch.h"
    weightinc=weights.resolve()/"provider-v11-weights.inc"
    storage=here/"provider-pipeline-storage.h"
    queue=here/"provider-queue-append.h"
    require(storage.is_file() and queue.is_file(),"provider helper headers")
    require(sha((weights/"weights.f32").read_bytes())=="28ca2be7a32c93504a2dc5fa7ca2e254e7465be1132138894a8e711acc78bb91","packed weights")
    s=p.read_text()
    s=once(s,"#include <cstdio>\n",'#include <cstdio>\n#include <memory>\n#include <new>\n#include "'+batch.as_posix()+'"\n#include "'+weightinc.as_posix()+'"\n#include "'+storage.as_posix()+'"\n')
    q=priv.read_text()
    q=once(q,"FfxPipelineState                    deckbildIdentityPipeline;","FfxPipelineState*                   deckbildModelPipelines;\n    bool                                deckbildDispatchFault;")
    priv.write_text(q,encoding="utf-8",newline="\n")
    start=s.index("        FfxPipelineDescription dbDesc{};")
    end=s.index("\n    }\n    // copy resources",start)
    s=s[:start]+'''        using namespace deckbild::provider314;
        Sizes dbSizes{};if(!ComputeSizes(64,64,dbSizes))return FFX_ERROR_BACKEND_API_ERROR;
        auto& api=context->contextDescription.backendInterface;
        auto allocate=[&](uint32_t slot,FfxResourceDescription desc,FfxHeapType heap,
                          FfxResourceStates state,const wchar_t* name,FfxResourceInitData init){
            FfxCreateResourceDescription d={heap,desc,state,name,slot,init};
            return api.fpCreateResource(&api,&d,context->effectContextId,&context->srvResources[slot]);
        };
        auto buffer=[&](uint32_t slot,uint32_t bytes,const wchar_t* name,bool weight){
            FfxResourceDescription d={FFX_RESOURCE_TYPE_BUFFER,FFX_SURFACE_FORMAT_UNKNOWN,bytes,4,0,1,
                FFX_RESOURCE_FLAGS_NONE,weight?FFX_RESOURCE_USAGE_READ_ONLY:FFX_RESOURCE_USAGE_UAV};
            return allocate(slot,d,weight?FFX_HEAP_TYPE_UPLOAD:FFX_HEAP_TYPE_DEFAULT,
                weight?FFX_RESOURCE_STATE_GENERIC_READ:FFX_RESOURCE_STATE_COMMON,name,
                weight?FfxResourceInitData::FfxResourceInitBuffer(sizeof(dbWeights),dbWeights):
                    FfxResourceInitData{FFX_RESOURCE_INIT_DATA_TYPE_UNINITIALIZED});
        };
        if(buffer(50,dbSizes.packed,L"DB_V11_packed",false)!=FFX_OK||
           buffer(51,dbSizes.work,L"DB_V11_work",false)!=FFX_OK||
           buffer(52,dbSizes.result,L"DB_V11_result",false)!=FFX_OK||
           buffer(53,dbSizes.weights,L"DB_V11_weights",true)!=FFX_OK)return FFX_ERROR_BACKEND_API_ERROR;
        for(uint32_t slot=54;slot<=55;++slot){
            const FfxResourceDescription d={FFX_RESOURCE_TYPE_TEXTURE2D,
                slot==54?FFX_SURFACE_FORMAT_R32G32B32A32_FLOAT:FFX_SURFACE_FORMAT_R32_FLOAT,
                64,64,1,1,FFX_RESOURCE_FLAGS_NONE,FFX_RESOURCE_USAGE_READ_ONLY};
            if(allocate(slot,d,FFX_HEAP_TYPE_DEFAULT,FFX_RESOURCE_STATE_COMPUTE_READ,
                 slot==54?L"DB_V11_oldColor":L"DB_V11_oldDepth",
                 {FFX_RESOURCE_INIT_DATA_TYPE_UNINITIALIZED})!=FFX_OK)return FFX_ERROR_BACKEND_API_ERROR;
        }
        // Pipeline objects are created only after the original SDK initialization succeeds.'''+s[end:]
    # Keep one pointer in the SDK's opaque memset-initialized context. Publish
    # the three independently allocated pipeline states only after base creation.
    s=once(s,"    return FFX_OK;\n}\n\nstatic FfxErrorCode fsr3upscalerRelease(",'''    if(context->srvResources[59].internalIndex>0){
        auto& api=context->contextDescription.backendInterface;
        FfxPipelineDescription dbDesc{};dbDesc.stage=FFX_BIND_COMPUTE_SHADER_STAGE;
        deckbild::provider314::CreateModelPipelines(context->deckbildModelPipelines,
            [&](uint32_t k,FfxPipelineState& pipe){
                return api.fpCreatePipeline(&api,FFX_EFFECT_FSR3UPSCALER,
                    static_cast<FfxPass>(0x44424950u+k),0,&dbDesc,context->effectContextId,&pipe)==FFX_OK
                    && pipe.pipeline && pipe.rootSignature;
            },[&](FfxPipelineState& pipe){
                ffxSafeReleasePipeline(&api,&pipe,context->effectContextId);
            });
        // Failure leaves the pointer null, and the original FSR path bypasses.
        // The extra registered resources remain owned by the SDK context until destroy.
    }
    return FFX_OK;
}

static FfxErrorCode fsr3upscalerRelease(''')
    s=once(s,"    ffxSafeReleasePipeline(&context->contextDescription.backendInterface, &context->deckbildIdentityPipeline, context->effectContextId);",
        '''    deckbild::provider314::DestroyModelPipelines(context->deckbildModelPipelines,[&](FfxPipelineState& pipe){
        ffxSafeReleasePipeline(&context->contextDescription.backendInterface,&pipe,context->effectContextId);
    });''')
    s=once(s,"context->deckbildIdentityPipeline.pipeline && context->deckbildIdentityPipeline.rootSignature && ","context->deckbildModelPipelines && context->deckbildModelPipelines[0].pipeline && context->deckbildModelPipelines[0].rootSignature && context->deckbildModelPipelines[1].pipeline && context->deckbildModelPipelines[1].rootSignature && context->deckbildModelPipelines[2].pipeline && context->deckbildModelPipelines[2].rootSignature && ")
    start=s.index("    if(dbEligible){")
    end=s.index("    scheduleDispatch(context, params, &context->pipelinePrepareInputs",start)
    s=s[:start]+'''    using namespace deckbild::provider314;
    std::unique_ptr<Batch> dbBatch;
    bool dbActive=false;
    if(dbEligible){
        auto& api=context->contextDescription.backendInterface;
        const auto depthId=context->srvResources[FFX_FSR3UPSCALER_RESOURCE_IDENTIFIER_INPUT_DEPTH];
        const auto motionId=context->srvResources[FFX_FSR3UPSCALER_RESOURCE_IDENTIFIER_INPUT_MOTION_VECTORS];
        const auto depthDesc=api.fpGetResourceDescription(&api,depthId);
        const auto motionDesc=api.fpGetResourceDescription(&api,motionId);
        const bool typed=depthDesc.type==FFX_RESOURCE_TYPE_TEXTURE2D&&depthDesc.format==FFX_SURFACE_FORMAT_R32_FLOAT&&
            motionDesc.type==FFX_RESOURCE_TYPE_TEXTURE2D&&motionDesc.format==FFX_SURFACE_FORMAT_R32G32_FLOAT&&
            depthDesc.width==64&&depthDesc.height==64&&depthDesc.depth==1&&depthDesc.mipCount==1&&
            motionDesc.width==64&&motionDesc.height==64&&motionDesc.depth==1&&motionDesc.mipCount==1&&
            params->depth.state==FFX_RESOURCE_STATE_COMPUTE_READ&&params->motionVectors.state==FFX_RESOURCE_STATE_COMPUTE_READ&&
            params->cameraNear==.1f&&params->cameraFar==100.f&&params->preExposure==1.f;
        Resources r{};r.color=dbOriginal;r.depth=depthId;r.motion=motionId;
        r.packed=context->srvResources[50];r.work=context->srvResources[51];r.result=context->srvResources[52];
        r.weights=context->srvResources[53];r.oldColor=context->srvResources[54];r.oldDepth=context->srvResources[55];r.corrected=dbPrivate;
        ComputeSizes(64,64,r.bytes);
        const FfxResourceInternal all[]={r.color,r.depth,r.motion,r.oldColor,r.oldDepth,r.packed,r.work,r.result,r.weights,r.corrected};
        void* objects[10]={};bool unique=Distinct(r);
        if(unique)for(unsigned i=0;i<10;++i){
            objects[i]=api.fpGetResource(&api,all[i]).resource;
            if(!objects[i])unique=false;
            for(unsigned j=0;j<i;++j)if(objects[i]==objects[j])unique=false;
        }
        PackConstants pc{};pc.width=64;pc.height=64;pc.reset=1;pc.linear=1;
        pc.nearM=pc.previousNearM=.1f;pc.farM=pc.previousFarM=100.f;
        pc.a=pc.previousA=100.f/(100.f-.1f);pc.b=pc.previousB=-.1f*pc.a;
        pc.scaleX=-2;pc.scaleY=2;pc.exposure=pc.previousExposure=1.f;
        Pipelines ps{context->deckbildModelPipelines[0],context->deckbildModelPipelines[1],context->deckbildModelPipelines[2]};
        if(typed&&unique){
            dbBatch.reset(new(std::nothrow) Batch);
            if(dbBatch&&dbBatch->Assemble(pc,r,ps)){
                // Two fully initialized private history textures, but model reset
                // deliberately disables temporal reuse. Real history is a later gate.
                FfxGpuJobDescription copies[2]{};
                for(unsigned i=0;i<2;++i){
                    auto& job=copies[i];job.jobType=FFX_GPU_JOB_COPY;
                    wcscpy_s(job.jobLabel,L"DB_V11_reset_history");
                    job.copyJobDescriptor.src=i?r.depth:r.color;job.copyJobDescriptor.dst=i?r.oldDepth:r.oldColor;
                }
                if(DeckBildAppendV11DX12(&api,context->effectContextId,copies,dbBatch->Jobs(),dbBatch->Count())){
                    context->srvResources[FFX_FSR3UPSCALER_RESOURCE_IDENTIFIER_INPUT_COLOR]=dbPrivate;
                    dbActive=true;std::fprintf(stderr,"DECKBILD_RESEARCH_V11_SCHEDULED_9\\n");
                }
            }
        }
    }
    if(!dbActive)std::fprintf(stderr,"DECKBILD_RESEARCH_V11_BYPASS\\n");
'''+s[end:]
    s=once(s,'#include "ffx_fsr3upscaler_private.h"','#include "ffx_fsr3upscaler_private.h"\n'+'''// Private link-time bridge in this source-built DX12 provider only.
extern "C" bool DeckBildCanStartNativeDX12(FfxInterface*,FfxUInt32) noexcept;
extern "C" bool DeckBildAppendV11DX12(FfxInterface*,FfxUInt32,const FfxGpuJobDescription*,const FfxGpuJobDescription*,uint32_t) noexcept;
''')
    s=once(s,"static FfxErrorCode fsr3upscalerDispatch(FfxFsr3UpscalerContext_Private* context, const FfxFsr3UpscalerDispatchDescription* params)\n{",'''static FfxErrorCode fsr3upscalerDispatch(FfxFsr3UpscalerContext_Private* context, const FfxFsr3UpscalerDispatchDescription* params)
{
    // Reject before native prefix scheduling if the serialized research
    // context cannot reserve its worst-case native job count.
    if(context->deckbildDispatchFault){
        std::fprintf(stderr,"DB_V11_CONTEXT_FAULT_LATCHED\\n");
        return FFX_ERROR_BACKEND_API_ERROR;
    }
    if(!DeckBildCanStartNativeDX12(&context->contextDescription.backendInterface,context->effectContextId))
        return FFX_ERROR_BACKEND_API_ERROR;''')
    s=once(s,'''    context->contextDescription.backendInterface.fpExecuteGpuJobs(&context->contextDescription.backendInterface, commandList, context->effectContextId);

    // release dynamic resources
    context->contextDescription.backendInterface.fpUnregisterResources(&context->contextDescription.backendInterface, commandList, context->effectContextId);

    return FFX_OK;
}''','''    const auto dbExecuteResult=context->contextDescription.backendInterface.fpExecuteGpuJobs(&context->contextDescription.backendInterface, commandList, context->effectContextId);

    // Release registrations even on error. The owner must discard a failed
    // command list; no retry or further dispatch on this context is allowed.
    const auto dbUnregisterResult=context->contextDescription.backendInterface.fpUnregisterResources(&context->contextDescription.backendInterface, commandList, context->effectContextId);
    if(dbExecuteResult!=FFX_OK||dbUnregisterResult!=FFX_OK){
        context->deckbildDispatchFault=true;
        return dbExecuteResult!=FFX_OK?dbExecuteResult:dbUnregisterResult;
    }
    return FFX_OK;
}''')
    p.write_text(s,encoding="utf-8",newline="\n")
    t=b.read_text()
    srcdir=here.parent/"d3d12"
    source=[(srcdir/"runway-scene-pool.hlsl").read_text(),(srcdir/"runway-cnn.hlsl").read_text(),
        "#define DECKBILD_LINEAR_TEXTURE 1\n"+(srcdir/"scene-linear-compose.hlsl").read_text()]
    # Embed the same HLSL consumed by the independent fixture, not a rewrite.
    require(all(')DB"' not in x for x in source),"raw delimiter")
    start=t.index("static FfxErrorCode DeckBildIdentityCreate(")
    end=t.index("FfxErrorCode CreatePipelineDX12(\n",start)
    helper=t[start:end]
    helper=once(helper,"DeckBildIdentityCreate(ID3D12Device* device,FfxPipelineState* out)",
        "DeckBildModelCreate(ID3D12Device* device,FfxPipelineState* out,uint32_t kind)")
    a=helper.index("    const char shader[]=");z=helper.index("    ID3DBlob* code=",a)
    embed="    const char* sources[]={\n"+",\n".join('R"DB('+x+')DB"' for x in source)+"\n};\n    if(kind>=3)return FFX_ERROR_BACKEND_API_ERROR;\n    const char* shader=sources[kind];\n"
    helper=helper[:a]+embed+helper[z:]
    helper=once(helper,'D3DCompile(shader,sizeof(shader)-1,"DeckBild_identity"','D3DCompile(shader,strlen(shader),"DeckBild_V11"')
    helper=once(helper,"ranges[0].NumDescriptors=1;","ranges[0].NumDescriptors=kind==1?2:1;")
    helper=once(helper,"ranges[1].NumDescriptors=1;","ranges[1].NumDescriptors=kind==0?5:kind==1?2:3;")
    a=helper.index("    out->rootSignature=root;");z=helper.index("    return FFX_OK;",a)
    helper=helper[:a]+'''    out->rootSignature=root;out->pipeline=pso;out->passId=0x44424950u+kind;
    out->srvTextureCount=kind==0?5:kind==1?0:1;
    out->srvBufferCount=kind==0?0:2;
    out->uavTextureCount=kind==2?1:0;
    out->uavBufferCount=kind==2?0:kind==1?2:1;
    out->constCount=1;
    for(uint32_t i=0;i<out->srvTextureCount;++i)out->srvTextureBindings[i].slotIndex=i;
    for(uint32_t i=0;i<out->srvBufferCount;++i)out->srvBufferBindings[i].slotIndex=out->srvTextureCount+i;
    for(uint32_t i=0;i<out->uavTextureCount;++i)out->uavTextureBindings[i].slotIndex=i;
    for(uint32_t i=0;i<out->uavBufferCount;++i)out->uavBufferBindings[i].slotIndex=out->uavTextureCount+i;
    wcscpy_s(out->name,L"DB_V11_research");
'''+helper[z:]
    t=t[:start]+helper+t[end:]
    t=once(t,"if(effect==FFX_EFFECT_FSR3UPSCALER && static_cast<uint32_t>(pass)==0x44424944u)\n        return DeckBildIdentityCreate(dx12Device,outPipeline);",
        "if(effect==FFX_EFFECT_FSR3UPSCALER && static_cast<uint32_t>(pass)>=0x44424950u && static_cast<uint32_t>(pass)<=0x44424952u)\n        return DeckBildModelCreate(dx12Device,outPipeline,static_cast<uint32_t>(pass)-0x44424950u);")
    # SDK's upload loop uses resource height, which aliases buffer stride.
    # Restrict correction to this private upload, check exact source data length.
    t=once(t,"        for (uint32_t currentRowIndex = 0; currentRowIndex < createResourceDescription->resourceDescription.height; ++currentRowIndex) {",
        '''        const bool dbWeightUpload=wcscmp(createResourceDescription->name,L"DB_V11_weights")==0 &&
            dx12ResourceDescription.Dimension==D3D12_RESOURCE_DIMENSION_BUFFER;
        if(dbWeightUpload && (initData.type!=FFX_RESOURCE_INIT_DATA_TYPE_BUFFER||initData.size!=4428||rowSizeInBytes!=4428||rowCount!=1)){
            dx12Resource->Unmap(0,nullptr);dx12Resource->Release();return FFX_ERROR_BACKEND_API_ERROR;
        }
        const uint32_t dbRows=dbWeightUpload?1u:createResourceDescription->resourceDescription.height;
        for (uint32_t currentRowIndex = 0; currentRowIndex < dbRows; ++currentRowIndex) {''')
    a=t.index("                if(wcscmp(GpuJob->jobLabel,L\"DeckBild_RESEARCH_identity_compute\")")
    z=t.index("\n                break;",a)
    t=t[:a]+'''                if(GpuJob->computeJobDescriptor.pipeline.passId>=0x44424950u &&
                   GpuJob->computeJobDescriptor.pipeline.passId<=0x44424952u && errorCode==FFX_OK)
                    std::fprintf(stderr,"DB_V11_RECORDED %ls\\n",GpuJob->jobLabel);'''+t[z:]
    # After a completed fixture fence, D3D12 buffers have decayed to COMMON.
    # Correct tracked state only for our three private buffers, at first pack.
    # No production caller is allowed to use this research assumption.
    anchor="                errorCode = executeGpuJobCompute(backendContext, GpuJob, dx12CommandList, effectContextId);"
    t=once(t,anchor,'''#if defined(DECKBILD_RESEARCH_FAULT_STEM)
                // Compile-time-only fault binary, never the parity candidate.
                if(GpuJob->computeJobDescriptor.pipeline.passId==0x44424951u &&
                   wcscmp(GpuJob->jobLabel,L"DB_V11_stem")==0){
                    errorCode=FFX_ERROR_BACKEND_API_ERROR;
                    std::fprintf(stderr,"DB_V11_FAULT_INJECTED stem\\n");
                    break;
                }
#endif
                if(wcscmp(GpuJob->jobLabel,L"DB_V11_pack")==0){
                    const auto idx=GpuJob->computeJobDescriptor.uavBuffers[0].resource.internalIndex;
                    backendContext->pResources[idx].currentState=FFX_RESOURCE_STATE_COMMON;
                }
                if(wcscmp(GpuJob->jobLabel,L"DB_V11_stem")==0){
                    for(unsigned i=0;i<2;++i){
                        const auto idx=GpuJob->computeJobDescriptor.uavBuffers[i].resource.internalIndex;
                        backendContext->pResources[idx].currentState=FFX_RESOURCE_STATE_COMMON;
                    }
                }
'''+anchor)
    # Explicit, private adapter to the exact DX12 backend; never infer owner
    # status from game observations. All callers remain serialized fixtures.
    t=once(t,"FfxErrorCode ScheduleGpuJobDX12(\n",'''static BackendContext_DX12* DeckBildQueueOwner(FfxInterface* api,FfxUInt32 effect) noexcept {
    if(!api||!api->scratchBuffer||api->fpScheduleGpuJob!=ScheduleGpuJobDX12||api->fpExecuteGpuJobs!=ExecuteGpuJobsDX12)return nullptr;
    auto* b=static_cast<BackendContext_DX12*>(api->scratchBuffer);
    if(!b->pGpuJobs||!b->pEffectContexts||effect>=b->maxEffectContexts||
       !b->pEffectContexts[effect].active||b->pEffectContexts[effect].effectId!=FFX_EFFECT_FSR3UPSCALER)return nullptr;
    for(uint32_t i=0;i<b->maxEffectContexts;++i)
        if(i!=effect&&b->pEffectContexts[i].active)return nullptr;
    return b;
}
extern "C" bool DeckBildCanStartNativeDX12(FfxInterface* api,FfxUInt32 effect) noexcept {
    auto* b=DeckBildQueueOwner(api,effect);
    return b&&deckbild::provider314::QueueFits(b->gpuJobCount,FFX_MAX_GPU_JOBS,deckbild::provider314::NativeDispatchMax,0);
}
extern "C" bool DeckBildAppendV11DX12(FfxInterface* api,FfxUInt32 effect,const FfxGpuJobDescription* history,
                                      const FfxGpuJobDescription* model,uint32_t count) noexcept {
    using namespace deckbild::provider314;
    auto* b=DeckBildQueueOwner(api,effect);
    if(!b||!history||!model||count!=ModelJobs)return false;
    for(uint32_t i=0;i<HistoryJobs;++i)
        if(history[i].jobType!=FFX_GPU_JOB_COPY||history[i].copyJobDescriptor.src.internalIndex<=0||
           history[i].copyJobDescriptor.dst.internalIndex<=0||
           history[i].copyJobDescriptor.src.internalIndex==history[i].copyJobDescriptor.dst.internalIndex)return false;
    for(uint32_t i=0;i<ModelJobs;++i){
        if(model[i].jobType!=FFX_GPU_JOB_COMPUTE)return false;
        const auto& j=model[i].computeJobDescriptor;
        if(j.pipeline.passId!=(i==0?0x44424950u:i==8?0x44424952u:0x44424951u)||
           !j.pipeline.pipeline||!j.pipeline.rootSignature||j.pipeline.constCount!=1||!j.cbs[0].data||
           j.cbs[0].num32BitEntries!=(i==0?20u:i==8?5u:12u))return false;
    }
    return AppendV11Jobs(b->pGpuJobs,b->gpuJobCount,FFX_MAX_GPU_JOBS,history,model,count);
}

FfxErrorCode ScheduleGpuJobDX12(
''')
    t=once(t,"    FFX_ASSERT(backendContext->gpuJobCount < FFX_MAX_GPU_JOBS);",'''    if(!backendContext->pGpuJobs||backendContext->gpuJobCount>=FFX_MAX_GPU_JOBS)
        return FFX_ERROR_INSUFFICIENT_MEMORY;
    FFX_ASSERT(backendContext->gpuJobCount < FFX_MAX_GPU_JOBS);''')
    # Unknown job types cannot silently pass in this dedicated research backend.
    start=t.index("FfxErrorCode ExecuteGpuJobsDX12(\n")
    finish=t.index("// VirtualAlloc()",start)
    execute=t[start:finish]
    execute=once(execute,"            default:\n                break;","            default:\n                errorCode=FFX_ERROR_BACKEND_API_ERROR;\n                break;")
    t=t[:start]+execute+t[finish:]
    # Preserve the first failure and invalidate the logical queue before the
    # dispatch-owned Batch (and its constant pointers) can be destroyed.
    t=once(t,'''        if (GpuJob->jobLabel[0]) {
            endMarkerDX12(backendContext, dx12CommandList);
        }
    }

    // check the execute function returned cleanly.
    FFX_RETURN_ON_ERROR(
        errorCode == FFX_OK,
        FFX_ERROR_BACKEND_API_ERROR);

    backendContext->gpuJobCount = 0;

    return FFX_OK;
}''','''        if (GpuJob->jobLabel[0]) {
            endMarkerDX12(backendContext, dx12CommandList);
        }
        if(errorCode!=FFX_OK){
            std::fprintf(stderr,"DB_V11_QUEUE_ABORT skipped=%u\\n",backendContext->gpuJobCount-currentGpuJobIndex-1);
            break;
        }
    }
    backendContext->gpuJobCount = 0;
    if(errorCode!=FFX_OK)std::fprintf(stderr,"DB_V11_QUEUE_CLEARED pending=%u\\n",backendContext->gpuJobCount);
    return errorCode;
}''')
    b.write_text('#include <cstring>\n#include "'+queue.as_posix()+'"\n'+t,encoding="utf-8",newline="\n")
    # Bind the research-only API wrapper to the explicit DX12 owner contract.
    owner=here/"provider-owner-gate.h"
    provider=root/"ffx-api/src/ffx_provider_fsr3upscale.cpp"
    v=provider.read_text()
    for before,after in OWNER_PATCH:
        v=once(v,before,after.replace("@OWNER_HEADER@",owner.as_posix()))
    provider.write_text(v,encoding="utf-8",newline="\n")
    rec=json.loads(receipt.read_bytes())
    rec.update(schema="deckbild-source-v11-integration-v1",patched_effect_sha256=sha(p.read_bytes()),
               patched_backend_sha256=sha(b.read_bytes()),patched_private_header_sha256=sha(priv.read_bytes()),
               source_sha256=[sha(x.encode()) for x in source],batch_sha256=sha(batch.read_bytes()),
               packed_weights_sha256=sha((weights/"weights.f32").read_bytes()),model_reset_every_frame=True,
               pipeline_storage_sha256=sha(storage.read_bytes()),pipeline_storage="context-owned-pointer-v1",
               queue_contract="atomic-append-2-plus-9-v1",queue_header_sha256=sha(queue.read_bytes()),
               native_dispatch_reserve=24,native_tail_reserve=9,
               fault_fixture="separate-compile-time-stem-v1",
               owner_contract="serial-dx12-fence-v1",owner_header_sha256=sha(owner.read_bytes()),
               patched_provider_sha256=sha(provider.read_bytes()),
               runtime_approved=False)
    receipt.write_text(json.dumps(rec,sort_keys=True,indent=2)+"\n")
if __name__=="__main__":main(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]))
