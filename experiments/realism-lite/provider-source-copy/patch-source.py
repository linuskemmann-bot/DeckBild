"""Fixture-only 3.1.4 source patch. No signed DLL modifications, no release."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path
SDK="c6efa6bf7f2027b3ec94f28578bb5965eabb9e55"
SOURCE="sdk/src/components/fsr3upscaler/ffx_fsr3upscaler.cpp"
def require(ok,why):
    if not ok:raise ValueError(why)
def main(root,receipt):
    require(subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()==SDK,"SDK pin")
    p=root/SOURCE
    raw=p.read_bytes()
    committed=subprocess.check_output(["git","-C",str(root),"show",SDK+":"+SOURCE])
    require(raw.replace(b"\r\n",b"\n")==committed.replace(b"\r\n",b"\n"),"source drift")
    s=raw.decode("utf-8-sig").replace("\r\n","\n")
    def once(a,b):
        nonlocal s
        require(s.count(a)==1,"source anchor "+a[:80]);s=s.replace(a,b)
    # Slot 59 is unused in the exact pinned SDK. Existing context destructor
    # walks the entire array, so this allocation follows the SDK lifecycle.
    h=(root/"sdk/include/FidelityFX/gpu/fsr3upscaler/ffx_fsr3upscaler_resources.h").read_text()
    import re
    ids=re.findall(r"^#define\s+FFX_FSR3UPSCALER_RESOURCE_IDENTIFIER_\w+\s+(\d+)\b",h,re.M)
    require("59" not in ids and "60" in ids,"private slot")
    once("// clear the SRV resources to NULL.","// DECKBILD RESEARCH ONLY: private texture slot 59, no public activation.\n    // clear the SRV resources to NULL.")
    once("    // copy resources to uavResrouces list",'''    // Research fixture only: fixed 64x64 max/render extent, one context and
    // serialized caller with a completed queue fence before next dispatch.
    // Allocate on context creation, never a game resource or an alias.
    if (contextDescription->maxRenderSize.width==64 && contextDescription->maxRenderSize.height==64 &&
        contextDescription->maxUpscaleSize.width==128 && contextDescription->maxUpscaleSize.height==128 &&
        contextDescription->flags==0) {
        const FfxResourceDescription desc={FFX_RESOURCE_TYPE_TEXTURE2D,
            FFX_SURFACE_FORMAT_R32G32B32A32_FLOAT,64,64,1,1,FFX_RESOURCE_FLAGS_NONE,FFX_RESOURCE_USAGE_READ_ONLY};
        const FfxCreateResourceDescription create={FFX_HEAP_TYPE_DEFAULT,desc,FFX_RESOURCE_STATE_COMPUTE_READ,
            L"DeckBild_RESEARCH_identity",59,{FFX_RESOURCE_INIT_DATA_TYPE_UNINITIALIZED}};
        const auto result=context->contextDescription.backendInterface.fpCreateResource(
            &context->contextDescription.backendInterface,&create,context->effectContextId,&context->srvResources[59]);
        if(result!=FFX_OK)return result;
    }
    // copy resources to uavResrouces list''')
    once("    scheduleDispatch(context, params, &context->pipelinePrepareInputs, dispatchSrcX, dispatchSrcY);",'''    // All checks before scheduling; the original resource index is restored
    // before backend execution/unregister. Backend supplies transitions.
    const auto dbOriginal=context->srvResources[FFX_FSR3UPSCALER_RESOURCE_IDENTIFIER_INPUT_COLOR];
    const auto dbPrivate=context->srvResources[59];
    const bool dbEligible=dbPrivate.internalIndex>0 && dbOriginal.internalIndex>0 &&
        dbOriginal.internalIndex!=dbPrivate.internalIndex && params->color.resource &&
        params->color.state==FFX_RESOURCE_STATE_COMPUTE_READ &&
        resourceDescInputColor.type==FFX_RESOURCE_TYPE_TEXTURE2D &&
        resourceDescInputColor.format==FFX_SURFACE_FORMAT_R32G32B32A32_FLOAT &&
        resourceDescInputColor.width==64 && resourceDescInputColor.height==64 &&
        resourceDescInputColor.depth==1 && resourceDescInputColor.mipCount==1 &&
        params->renderSize.width==64 && params->renderSize.height==64 &&
        params->upscaleSize.width==128 && params->upscaleSize.height==128 &&
        !params->exposure.resource && !params->reactive.resource &&
        !params->transparencyAndComposition.resource && !params->flags;
    if(dbEligible){
        FfxGpuJobDescription job={FFX_GPU_JOB_COPY};
        wcscpy_s(job.jobLabel,L"DeckBild_RESEARCH_identity_copy");
        job.copyJobDescriptor.src=dbOriginal;
        job.copyJobDescriptor.dst=dbPrivate;
        const auto status=context->contextDescription.backendInterface.fpScheduleGpuJob(
            &context->contextDescription.backendInterface,&job);
        if(status!=FFX_OK)return status;
        context->srvResources[FFX_FSR3UPSCALER_RESOURCE_IDENTIFIER_INPUT_COLOR]=dbPrivate;
        std::fprintf(stderr,"DECKBILD_RESEARCH_COPY_SCHEDULED\\n");
    }else{
        std::fprintf(stderr,"DECKBILD_RESEARCH_COPY_BYPASS\\n");
    }
    scheduleDispatch(context, params, &context->pipelinePrepareInputs, dispatchSrcX, dispatchSrcY);''')
    once("    context->resourceFrameIndex = (context->resourceFrameIndex + 1) % FSR3UPSCALER_MAX_QUEUED_FRAMES;",
         "    context->srvResources[FFX_FSR3UPSCALER_RESOURCE_IDENTIFIER_INPUT_COLOR]=dbOriginal;\n    context->resourceFrameIndex = (context->resourceFrameIndex + 1) % FSR3UPSCALER_MAX_QUEUED_FRAMES;")
    # Prove actual execution of the specific job, not just its scheduling.
    backend=root/"sdk/src/backends/dx12/ffx_dx12.cpp"
    braw=backend.read_bytes()
    bcommit=subprocess.check_output(["git","-C",str(root),"show",SDK+":sdk/src/backends/dx12/ffx_dx12.cpp"])
    require(braw.replace(b"\r\n",b"\n")==bcommit.replace(b"\r\n",b"\n"),"backend drift")
    b=braw.decode("utf-8-sig").replace("\r\n","\n")
    anchor="                errorCode = executeGpuJobCopy(backendContext, GpuJob, dx12CommandList);"
    require(b.count(anchor)==1,"copy execution anchor")
    b=b.replace(anchor,anchor+'''
                if(wcscmp(GpuJob->jobLabel,L"DeckBild_RESEARCH_identity_copy")==0 &&
                   errorCode==FFX_OK)
                    std::fprintf(stderr,"DECKBILD_RESEARCH_COPY_RECORDED\\n");''')
    p.write_text("#include <cstdio>\n"+s,encoding="utf-8",newline="\n")
    backend.write_text("#include <cstdio>\n#include <cwchar>\n"+b,encoding="utf-8",newline="\n")
    receipt.write_text(json.dumps({"schema":"deckbild-source-copy-patch-v1","sdk_revision":SDK,
        "original_effect_sha256":hashlib.sha256(committed).hexdigest(),
        "patched_effect_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),
        "original_backend_sha256":hashlib.sha256(bcommit).hexdigest(),
        "patched_backend_sha256":hashlib.sha256(backend.read_bytes()).hexdigest(),
        "fixture_only":True,"runtime_approved":False,"physical_game_approved":False},indent=2)+"\n")
if __name__=="__main__":main(Path(sys.argv[1]),Path(sys.argv[2]))
