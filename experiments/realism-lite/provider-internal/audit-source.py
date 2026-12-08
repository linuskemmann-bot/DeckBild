"""Pin and verify the actual source boundary, not the signed binary's behavior."""
import argparse,hashlib,json,subprocess
from pathlib import Path
SDK="7539ae8b6568ad29ed78a753404351daf3b5cca7"
FSR="Kits/FidelityFX/upscalers/fsr3/internal/ffx_fsr3upscaler.cpp"
BACKEND="Kits/FidelityFX/backend/dx12/ffx_dx12.cpp"
PROVIDER="Kits/FidelityFX/upscalers/fsr3/internal/ffx_provider_fsr3upscale.cpp"
def require(ok,why):
    if not ok:raise ValueError(why)
def ordered(s,markers):
    pos=0
    for m in markers:
        p=s.find(m,pos);require(p>=0,"missing or reordered source witness "+m);pos=p+len(m)
def main(root,out):
    require(subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()==SDK,"SDK revision")
    source={p:(root/p).read_text(encoding="utf-8-sig") for p in (FSR,BACKEND,PROVIDER)}
    s=source[FSR]
    start=s.index("static FfxErrorCode fsr3upscalerDispatch(");s=s[start:s.index("FFX_API FfxErrorCode ffxFsr3UpscalerContextCreate",start)]
    ordered(s,["fpRegisterResource(&context->contextDescription.backendInterface, &params->color",
               "fpRegisterResource(&context->contextDescription.backendInterface, &params->depth",
               "fpRegisterResource(&context->contextDescription.backendInterface, &params->motionVectors",
               "scheduleDispatch(context, params, &context->pipelinePrepareInputs",
               "fpExecuteGpuJobs(&context->contextDescription.backendInterface, commandList",
               "fpUnregisterResources(&context->contextDescription.backendInterface, commandList"])
    s=source[FSR];start=s.index("static void scheduleDispatch(");s=s[start:s.index("FFX_API FfxErrorCode ffxFsr3UpscalerGetSharedResourceDescriptions",start)]
    ordered(s,["pipeline->srvTextureBindings[currentShaderResourceViewIndex].resourceIdentifier",
               "context->srvResources[currentResourceId]",
               "jobDescriptor.srvTextures[currentShaderResourceViewIndex].resource = currentResource",
               "fpScheduleGpuJob"])
    s=source[BACKEND];start=s.index("static FfxErrorCode executeGpuJobCompute(")
    ordered(s[start:],["SetComputeRootSignature(dx12RootSignature)","SetDescriptorHeaps(1, &dx12DescriptorHeap)","dx12CommandList->Dispatch("])
    start=s.index("FfxErrorCode ExecuteGpuJobsDX12(\n")
    ordered(s[start:],["backendContext->gpuJobCount","&backendContext->pGpuJobs[currentGpuJobIndex]","executeGpuJobCompute(","backendContext->gpuJobCount = 0"])
    require("ffxFsr3UpscalerContextDispatch(&internal_context->context, &dispatchParameters)" in source[PROVIDER],"provider mapping")
    missing=not any(root.rglob("ffx_fsr3upscaler_prepare_inputs_pass_permutations.h"))
    receipt={"schema":"deckbild-provider-source-boundary-v1","sdk_revision":SDK,
             "sources":{p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in source},
             "registration_before_jobs":True,"color_role_maps_to_srv_index":True,
             "backend_binds_own_root_and_heap":True,"execute_before_unregister":True,
             "generated_shader_permutation_header_absent":missing,
             "actual_binary_internals_verified":False,"sdk_provider_rebuilt":False,
             "runtime_approved":False,"physical_game_approved":False}
    out.write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    print("V2_PROVIDER_SOURCE_BOUNDARY_PASS",SDK,"missing_generated_shader_header="+str(missing),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("sdk",type=Path);p.add_argument("receipt",type=Path)
    a=p.parse_args();main(a.sdk,a.receipt)
